# F03 · Notificaciones (Lambda notificador)

Estado: Implementada (verificada 2026-12-20: `/verificar` y F03-T14 en AWS) · Aprobada por Sam el 2026-12-13 · Responsable: Sam · Historias: HU-02, HU-07, HU-08, HU-09 · Tarea: S3-02

## Para qué sirve

Es el único componente que envía correos (invariante 3). Convierte cada mensaje de la cola en correos individuales y los envía con SES sin bloquear la web, aunque un aviso tenga muchos destinatarios. Sin F03 ningún correo sale: cubre los puntos 1 (correo de confirmación), 2 (llegada del aviso) y 3 (recordatorio) del objetivo final, y los criterios de éxito 1, 2, 3 y 5 de la demo (el enlace de baja sale en cada aviso).

## Alcance

- Dentro:
  - Manejadores en `lambda/notificador/handler.py` para los cinco tipos de mensaje de `specs/02-arquitectura.md`: `confirmacion`, `aviso`, `recordatorio`, `cancelacion` y `correo`.
  - Fan-out: de un `aviso`, `recordatorio` o `cancelacion` a un mensaje `correo` por destinatario.
  - Textos de los correos en español: confirmación, aviso, recordatorio y cancelación.
  - Copia del módulo de tokens en `lambda/notificador/tokens.py`, con prueba de interoperabilidad con `app/tokens.py` (cierra X-09).
  - Lectura de la clave de tokens de SSM una vez por arranque de la Lambda, y clave fija de desarrollo en local.
  - Elección del adaptador de correo (SES o log) al cargar la Lambda (lo que CA-00.15 deja para F03).
  - Ritmo de envío limitado para no superar la cuota de SES.
  - Funcionamiento en local con `notificador-local`: los correos se ven en su consola.
- Fuera:
  - SMS, push, seguimiento de aperturas o rebotes.
  - Idempotencia estricta: un reintento puede repetir correos (ver "Reglas").
  - Avisar a quien se quitó de un corte al editarlo (decisión 6 de F02).
  - Comprobar, al enviar, que el destinatario no se dio de baja entre el fan-out y el envío.
  - Reintentos propios más allá de los de SQS y la DLQ.
  - Empaquetar y desplegar la Lambda (I03, I04 y X-07).

## Criterios de aceptación

### Forma de los mensajes

- **CA-03.1** Dado un mensaje cuyo cuerpo no es JSON, no lleva `"version": 1` o trae un `tipo` desconocido, cuando la Lambda lo procesa, entonces registra un error con el `messageId` y el motivo (sin el cuerpo) y lo reporta como fallido. SQS lo reintenta y, al cumplir 3 recepciones, el mensaje pasa a la DLQ (CA-I03.5), donde queda para revisarlo. Los demás mensajes del lote se procesan normalmente.
- **CA-03.2** Dado un mensaje de tipo conocido al que le falta un campo del contrato (por ejemplo, `corte_id` en un `aviso` o `email` en un `correo`), o que trae un `plantilla` distinto de `aviso`, `recordatorio` o `cancelacion`, cuando se procesa, entonces se trata como en CA-03.1.

### Confirmación

- **CA-03.3** Dado un mensaje `confirmacion` con `email` y `barrios`, cuando se procesa, entonces se envía un único correo a `email` con:
  - asunto "Confirma tu suscripción a AvisaCorte";
  - los nombres de los barrios, tomados de `avisacorte-barrios`;
  - el enlace `URL_PUBLICA + "/confirmar?token=" + token`, con un token `confirmar` firmado con el formato de `02-arquitectura.md` (`e` = `email`, `b` = `barrios`, `t` = momento del envío en segundos enteros), válido 48 horas;
  - una línea que dice que, si la persona no pidió la suscripción, puede ignorar el correo.

  El token que firma la Lambda lo acepta `GET /confirmar` de la app (CA-03.13).

### Fan-out

- **CA-03.4** Dado un mensaje `aviso`, `recordatorio` o `cancelacion` de un corte que existe, cuando se procesa, entonces la Lambda:
  - lee el corte de `avisacorte-cortes` por su `corte_id`;
  - consulta, por cada barrio del corte, las suscripciones `confirmada` de `avisacorte-suscripciones` con `Query` por `barrio_id` y paginando (nunca con `Scan`);
  - elimina los correos repetidos: quien sigue dos barrios del mismo corte recibe un solo correo;
  - encola en `avisacorte-avisos` un mensaje `{"version": 1, "tipo": "correo", "plantilla": <tipo>, "corte_id": …, "email": …}` por destinatario, en lotes de hasta 10 (`SendMessageBatch`).
- **CA-03.5** Dado un `aviso` o un `recordatorio` de un corte `cancelado`, cuando se procesa, entonces no se encola ningún `correo` y se registra una línea que lo explica. Esto cubre la carrera entre editar y cancelar de F02, en la que un `aviso` puede llegar después de la `cancelacion`. Dada una `cancelacion` de un corte que sigue `programado`, tampoco se encola nada.
- **CA-03.6** Dado un corte cuyos barrios no tienen suscriptores `confirmada` (o solo tienen `pendiente`), cuando se procesa su `aviso`, `recordatorio` o `cancelacion`, entonces no se encola ningún `correo` y el mensaje se da por procesado, sin error.
- **CA-03.7** Dado un `aviso`, `recordatorio` o `cancelacion` con un `corte_id` que no existe en la tabla, cuando se procesa, entonces se registra un error y el mensaje se reporta como fallido (termina en la DLQ, como en CA-03.1).
- **CA-03.8** Dado que `SendMessageBatch` rechaza alguna entrada o falla la lectura de DynamoDB durante el fan-out, cuando se procesa el mensaje, entonces ese mensaje se reporta como fallido para que SQS lo reintente. Los `correo` que ya se encolaron no se retiran, así que un reintento puede repetir correos a algunos destinatarios (ver "Reglas").

### Envío (`correo`)

- **CA-03.9** Dado un mensaje `correo` de un corte `programado` (plantillas `aviso` y `recordatorio`) o `cancelado` (plantilla `cancelacion`), cuando se procesa, entonces se lee el corte y se envía un único correo de texto a `email`, desde `REMITENTE`, con:
  - el servicio (`agua` → "agua", `energia` → "energía");
  - los nombres de los barrios del corte, tomados de `avisacorte-barrios`;
  - el inicio y el fin en hora de Colombia, con el formato de la app (`3 de diciembre de 2026, 8:00 a. m.`);
  - la descripción;
  - el enlace a la fuente si el corte tiene `fuente_url`;
  - el enlace de baja `URL_PUBLICA + "/baja?token=" + token`, con un token `baja` firmado (`e` = `email`).

  Los asuntos son:
  - `aviso`: "Corte de agua en San Fernando el 3 de diciembre";
  - `recordatorio`: "Recordatorio: corte de agua en San Fernando el 3 de diciembre";
  - `cancelacion`: "Cancelado: corte de agua en San Fernando el 3 de diciembre".

  Con dos barrios, el asunto los nombra a los dos ("en San Fernando y El Ingenio"); con tres o más, nombra el primero y cuenta el resto ("en San Fernando y 4 barrios más"). La fecha del asunto es el día del inicio en hora de Colombia. El correo nombra los barrios del corte, no solo los del suscriptor, y el contrato del mensaje `correo` no cambia (decisión 7).
- **CA-03.10** Dado un `correo` con plantilla `aviso` o `recordatorio` de un corte que ya está `cancelado`, cuando se procesa, entonces no se envía nada y el mensaje se da por procesado. Así, quien recibe la cancelación no recibe después un aviso viejo del mismo corte, aunque la cola no garantice el orden.
- **CA-03.11** Dado que SES rechaza un envío o falla la lectura del corte, cuando se procesa el mensaje `correo`, entonces solo ese mensaje se reporta como fallido (respuesta parcial del lote) y los demás mensajes del lote no se reenvían. En sandbox, un destinatario no verificado hace que SES rechace el envío: el mensaje termina en la DLQ al tercer intento.
- **CA-03.12** Dado un lote con varios `correo`, cuando se procesa, entonces entre un envío a SES y el siguiente pasa al menos `1 / CORREOS_POR_SEGUNDO` segundos, para no superar la cuota de envío de SES (1 por segundo en sandbox). La espera se puede reemplazar en las pruebas para que no tarden. `CORREOS_POR_SEGUNDO` vale 1 mientras SES esté en sandbox, o `0.5` (con punto) con el plan B de CA-I03.6 (decisión 8).

### Tokens y clave

- **CA-03.13** Dados `lambda/notificador/tokens.py` y `app/tokens.py` con la misma clave, cuando una copia firma un token `confirmar` o `baja`, entonces la otra lo verifica y recupera el mismo propósito, correo y barrios; y un token firmado con otra clave no se acepta. Lo comprueba una prueba que importa las dos copias (cierra X-09).
- **CA-03.14** Dado `APP_ENV=prod`, cuando la Lambda arranca, entonces lee una sola vez el parámetro `SecureString` de `PARAM_CLAVE_TOKENS` (descifrado) y lo usa tal cual como clave, igual que la app (CA-01.12). Si falta `PARAM_CLAVE_TOKENS` o `REMITENTE`, la carga de la Lambda falla con un error que nombra la variable. Dado `APP_ENV=local`, no se lee SSM y se usa la misma clave fija de desarrollo que la app, para que los enlaces de los correos de `notificador-local` funcionen en `docker compose`.
- **CA-03.15** Dado que la Lambda se carga con `APP_ENV=prod`, entonces las dependencias del `handler` (`handler.DEPENDENCIAS`) quedan con el adaptador de SES de `correo_desde_entorno()` antes de procesar el primer mensaje (lo que CA-00.15 deja para F03). En `notificador-local` se mantiene el adaptador local.

### Logs

- **CA-03.16** Ningún log de la Lambda contiene un correo completo (se enmascara: `s***@dominio.com`), un token ni el cuerpo de un mensaje. Se registra:
  - una línea por fan-out con `corte_id`, tipo y número de destinatarios;
  - una línea por correo enviado con la plantilla (`confirmacion`, `aviso`, `recordatorio` o `cancelacion`) y el `corte_id` si lo hay, que sirve para la métrica "correos enviados" de S5-04.

### De punta a punta

- **CA-03.17** **Verificación manual** en `docker compose`: suscribirse desde `/`, ver el correo de confirmación en la consola de `notificador-local`, abrir su enlace (200), registrar un corte en un barrio suscrito, ver el aviso con el enlace de baja, encolar a mano un `recordatorio` (en local Scheduler solo escribe en el log), cancelar el corte, ver la cancelación y abrir el enlace de baja (200). Se anota en `README.md` y en `tasks.md`. Decisión de Sam (2026-12-13, confirmada el 2026-12-20): en local el recorrido se hizo con `curl`, y el de clics en un navegador se hizo en AWS junto con CA-03.18.
- **CA-03.18** **Verificación manual** en AWS (S4-05): con SES real, el correo de confirmación llega a un buzón verificado, el aviso llega en menos de 2 minutos después de registrar el corte (criterio de éxito 2) y llega el recordatorio (criterio de éxito 3). El recordatorio se prueba con `HORAS_RECORDATORIO=1` y un corte que empiece en 1 hora y unos minutos, o, sin cambiar la variable (decisión de Sam, 2026-12-20), con un corte que empiece en 12 horas y unos minutos.

## Reglas y validaciones

- Nombres del glosario y contratos de `specs/02-arquitectura.md` tal cual: cola `avisacorte-avisos`, tablas `avisacorte-cortes`, `avisacorte-suscripciones` y `avisacorte-barrios`, mensajes `confirmacion`, `aviso`, `recordatorio`, `cancelacion` y `correo`, variables `REMITENTE`, `URL_PUBLICA` y `PARAM_CLAVE_TOKENS`.
- La Lambda solo importa la biblioteca estándar, `boto3`/`botocore` y su propio paquete (CA-00.17). No puede importar `app/`. Por eso tiene su propia copia de los tokens (CA-03.13) y del formato de fechas para mostrar (`para_mostrar` de `app/fechas.py`); la copia de fechas se prueba con los mismos ejemplos que la de la app.
- La Lambda lee el corte cada vez que procesa un mensaje. Así, un recordatorio de un corte editado usa las horas nuevas y uno de un corte cancelado no envía nada (lo que F02 espera de F03).
- Los nombres de los barrios se leen de `avisacorte-barrios` con lecturas por clave, sin `Scan` (ADR-0006 solo cubre a la app). Si un `barrio_id` ya no está en el catálogo, se muestra el `barrio_id`.
- Correos solo en texto plano, como el adaptador de SES de F00 (decisión 6).
- Los correos repetidos se aceptan: SQS entrega cada mensaje al menos una vez y el fan-out se reintenta completo si falla (CA-03.8). Con pocos suscriptores en la demo, el riesgo es bajo.
- La concurrencia reservada de la Lambda es 1 mientras SES esté en sandbox (CA-I03.6). Junto con CA-03.12, eso mantiene el envío dentro de la cuota. Si la cuenta no deja reservar concurrencia, el plan B de CA-I03.6 limita el disparador a 2 copias y baja `CORREOS_POR_SEGUNDO` a `0.5`: un lote de 10 tarda unos 20 segundos, así que conviene un timeout de 60 segundos y una visibilidad de 6 minutos. Con lotes de 10 y 1 correo por segundo, una invocación dura unos 10 segundos: el timeout de la Lambda debe ser de al menos 30 segundos, y la visibilidad de la cola, 6 veces ese timeout (CA-I03.5).
- El enlace de baja da de baja todas las suscripciones del correo (F01, `GET /baja`), no solo la del barrio del corte.

## Dependencias

- Infraestructura (I02 e I03, tareas de Carlos, todas hechas al 2026-12-20):
  - identidad de SES `cortes.femride-demo.com` verificada y, mientras siga en sandbox, buzones de la demo verificados (CA-I02.1, CA-I02.3, S1-05);
  - Lambda `avisacorte-notificador` mapeada a la cola con lotes de 10, `ReportBatchItemFailures`, concurrencia reservada 1 y timeout de al menos 30 segundos (CA-I03.6, S3-04);
  - DLQ con 3 recepciones y visibilidad de la cola de al menos 6 veces el timeout (CA-I03.5, S3-04);
  - rol de la Lambda (CA-I03.12): `dynamodb:GetItem` y `BatchGetItem` en `avisacorte-cortes` y `avisacorte-barrios`, `dynamodb:Query` en `avisacorte-suscripciones`, `sqs:SendMessage` (y las de lectura del mapeo) en la cola, `ses:SendEmail` sobre la identidad, `ssm:GetParameter` y `kms:Decrypt` sobre el parámetro de la clave, y logs;
  - variables `APP_ENV=prod`, `REMITENTE`, `URL_PUBLICA`, `PARAM_CLAVE_TOKENS`, `CORREOS_POR_SEGUNDO`, `COLA_AVISOS_URL` y las de las tablas.
- Empaquetado de la Lambda con `notificador/` en la raíz del zip (X-07, I04).
- F01: contrato de tokens y `GET /confirmar` y `GET /baja`. F02: produce `aviso`, `recordatorio` y `cancelacion`, y deja `estado` antes de encolar.
- Al planificar hay que:
  - actualizar `specs/02-arquitectura.md`: la variable nueva `CORREOS_POR_SEGUNDO`, las variables de la Lambda (tablas, cola, `URL_PUBLICA`), y los asuntos de los correos;
  - agregar a `docker compose` las variables que `notificador-local` necesita para leer las tablas y encolar;
  - proponer a Carlos el ajuste de CA-I03.6 (timeout de la Lambda) y de CA-I03.12 (permisos del rol de la Lambda);
  - comprobar que moto simula `SendMessageBatch` con fallos parciales, o simularlo con un doble.

## Decisiones propuestas

Aprobadas por Sam con la spec (2026-12-13).

1. Se amplía el antiguo CA-03.4: un `aviso` o un `recordatorio` de un corte `cancelado` no envía correos (CA-03.5), y tampoco un `correo` pendiente de ese corte (CA-03.10). Es la propuesta que dejó el primer `/verificar` de F02.
2. Un mensaje inválido no se descarta en silencio: se reporta como fallido y termina en la DLQ tras 3 recepciones, para poder revisarlo (CA-03.1). Esto corrige la contradicción del borrador ("se descarta" y "termina en la DLQ").
3. Un `corte_id` inexistente también termina en la DLQ (CA-03.7), porque indica un error en F02 o en los datos.
4. Se aceptan correos repetidos por reintentos; no se implementa idempotencia (CA-03.8).
5. El ritmo de envío se limita en el código con `CORREOS_POR_SEGUNDO`, además de la concurrencia reservada (CA-03.12).

Preguntas resueltas por Sam el 2026-12-13:

6. (X-03) Los correos van solo en texto plano.
7. Los correos nombran los barrios del corte: el cuerpo los lista todos y el asunto nombra los primeros (CA-03.9). El mensaje `correo` no cambia.
8. Se acepta la variable nueva `CORREOS_POR_SEGUNDO`, en 1 mientras SES esté en sandbox (CA-03.12), o en `0.5` (con punto) con el plan B de concurrencia de CA-I03.6 (2026-12-20).

Precisiones al implementar (F03-T06, 2026-12-13), sin cambio de comportamiento:

- CA-03.15 nombraba `handler.CORREO`, la variable de F00. Como dice el plan aprobado, el adaptador de correo vive ahora dentro de `handler.DEPENDENCIAS`, junto con la clave, los clientes y el ritmo.
- "Cuando la Lambda arranca" (CA-03.14 y CA-03.15) es la primera invocación de cada contenedor, antes de procesar su primer mensaje (ver el plan).
- (F03-T07) CA-03.16 vale para el envío por SES. En local, el adaptador `CorreoLocal` escribe el correo completo en la consola de `notificador-local`, con el enlace y su token, porque CA-03.17 pide abrirlo desde ahí (CA-00.14); el destinatario sale enmascarado y la clave local es fija y no es secreta. En `prod` no se usa ese adaptador.

## Preguntas abiertas

Ninguna.
