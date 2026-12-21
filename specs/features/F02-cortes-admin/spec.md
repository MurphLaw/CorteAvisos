# F02 · Panel de administración de cortes

Estado: Implementada (verificada 2026-12-20, `/verificar` y recorrido en AWS) · Aprobada por Sam el 2026-12-07 · Responsable: Sam · Historias: HU-04, HU-05, HU-06 · Tarea: S3-01

## Para qué sirve

Permite registrar en minutos cada corte anunciado y que el aviso y el recordatorio salgan solos. Cubre los puntos 2 ("registro de un corte en `/admin` y llegada del aviso") y 3 ("recordatorio automático 12 horas antes") del objetivo final, y los criterios de éxito 2 y 3 de la demo.

## Alcance

- Dentro:
  - `GET /admin`: lista de cortes y formulario de corte nuevo.
  - `POST /admin/cortes`: registrar un corte, encolar el `aviso` y crear el horario de recordatorio.
  - `GET /admin/cortes/{corte_id}`: formulario de edición con los datos actuales. Es una ruta nueva; hay que agregarla a `02-arquitectura.md`.
  - `POST /admin/cortes/{corte_id}`: editar un corte y reemplazar su horario de recordatorio.
  - `POST /admin/cortes/{corte_id}/cancelar`: cancelar un corte, borrar su horario y encolar la `cancelacion`.
  - Lectura de la identidad del administrador desde el encabezado `x-amzn-oidc-data` del ALB, y administrador simulado en local.
  - Repositorio de la tabla `avisacorte-cortes` (escritura y lectura por el índice `por-mes`). F04 reutiliza la lectura.
  - `borrar(nombre)` en el puerto de horarios (F00 lo dejó pendiente para F02).
- Fuera:
  - Login propio. Lo hace el ALB con Cognito (invariante 6).
  - Roles distintos de administrador, carga masiva de cortes, lectura automática de anuncios.
  - Borrar cortes. Un corte solo se cancela, y queda en la tabla.
  - Editar un corte que ya empezó, o reactivar uno cancelado.
  - Historial de cambios de un corte.
  - Verificar la firma del JWT de `x-amzn-oidc-data`. Es trabajo futuro (decisión 5).
  - Avisar a los suscriptores de un barrio que se quitó de un corte al editarlo.
  - Evitar cortes repetidos por doble envío del formulario. Si pasa, el administrador cancela uno.
  - Paginación de la lista: en el prototipo hay pocos cortes por mes.
  - Responder en HTML a peticiones que un navegador no envía (multipart mal formado o campos enviados como archivo): dan 400 o 422 en JSON, incluso sin identidad. En `prod` no llegan a la app sin pasar por el login del ALB.

## Criterios de aceptación

### Acceso

- **CA-02.1** Dado `APP_ENV=prod`, cuando llega a cualquier ruta de `/admin` (GET o POST) una petición sin el encabezado `x-amzn-oidc-data`, o con uno que no se puede leer, entonces la respuesta es 401 y no se lee ni se cambia nada. Dado `APP_ENV=local`, la app usa un administrador simulado con un correo fijo de desarrollo y no exige el encabezado. **Verificación mixta:** lo anterior se prueba de forma automática; que el ALB lleve al login de Cognito a quien no tiene sesión, y que la app nunca reciba esa petición, se verifica a mano en S4-05 (CA-I03.10).
- **CA-02.2** Dado `APP_ENV=prod` y un encabezado `x-amzn-oidc-data` legible (un JWT cuya carga en base64url es JSON con `email`), cuando se registra un corte, entonces `creado_por` toma ese correo. La app decodifica la carga y no verifica la firma (decisión 5). Un encabezado sin tres partes, con una carga que no es JSON o sin `email` cuenta como ilegible (CA-02.1). En local, `creado_por` toma el correo del administrador simulado.

### Lista (`GET /admin`)

- **CA-02.3** Dado que hay cortes cuyo `mes` es el mes actual o el siguiente (en UTC), cuando se abre `GET /admin`, entonces la respuesta es 200 con HTML en español que:
  - lista esos cortes ordenados por `inicio`, con servicio, nombres de los barrios, inicio y fin en hora de Colombia, descripción, enlace a la fuente si existe y estado (`programado` o `cancelado`);
  - muestra los enlaces "Editar" y "Cancelar" solo en los cortes que se pueden editar o cancelar (CA-02.10);
  - incluye el formulario de corte nuevo, con los barrios del catálogo agrupados por comuna y ordenados por nombre, como en F01 (CA-01.13).

  La lectura usa el índice `por-mes`, nunca un `Scan` de `avisacorte-cortes`.

### Registro (`POST /admin/cortes`)

El formulario envía `servicio`, `barrios` (uno o varios `barrio_id`), `inicio` y `fin` (fecha y hora de Colombia, sin zona: `2026-12-10T08:00`), `descripcion` y `fuente_url` (opcional).

- **CA-02.4** Dado un formulario válido, cuando se envía, entonces:
  - se guarda en `avisacorte-cortes` un corte con `corte_id` (ULID generado por la app), `servicio`, `barrios` (sin repetidos), `inicio` y `fin` en UTC, `descripcion`, `fuente_url` si vino, `estado = programado`, `creado_por` (CA-02.2) y `mes`;
  - se encola un único mensaje `{"version": 1, "tipo": "aviso", "corte_id": …}`;
  - la respuesta es 303 a `/admin`.
- **CA-02.5** Dado un corte nuevo cuyo `inicio − HORAS_RECORDATORIO` es al menos 1 minuto posterior al momento del registro, cuando se registra, entonces se crea un horario único de EventBridge Scheduler:
  - nombre `avisacorte-recordatorio-<corte_id>`, en el grupo `SCHEDULER_GRUPO`;
  - expresión `at(inicio − HORAS_RECORDATORIO)` en zona `America/Bogota` (invariante 7);
  - destino la cola de `COLA_AVISOS_URL`, con el rol `SCHEDULER_ROL_ARN` y el mensaje `{"version": 1, "tipo": "recordatorio", "corte_id": …}`;
  - `ActionAfterCompletion = DELETE`, para que Scheduler lo borre al ejecutarse (cierra X-04);
  - el nombre del horario se guarda en el atributo `horario` del corte.

  Si el inicio está más cerca, no se crea el horario, el corte no lleva `horario` y el `aviso` se encola igual.
- **CA-02.6** Dado uno de estos casos, cuando se envía el formulario, entonces la respuesta es 422 con el formulario otra vez, el error en español junto al campo y los valores que la persona escribió; y no se guarda, no se encola ni se crea ningún horario:
  - `servicio` distinto de `agua` o `energia`;
  - ningún barrio, o un `barrio_id` que no está en el catálogo;
  - `inicio` o `fin` ausentes o con formato inválido;
  - `inicio` en el pasado;
  - `fin` igual o anterior a `inicio`;
  - `descripcion` vacía o de más de 500 caracteres;
  - `fuente_url` que no empieza por `http://` o `https://`, o de más de 500 caracteres.
- **CA-02.7** Dado un `inicio` de `2026-12-10T08:00` en el formulario, cuando se guarda el corte, entonces `inicio` queda como `2026-12-10T13:00:00Z` (UTC, formato de `02-arquitectura.md`) y `mes` como `2026-12`, calculado del `inicio` en UTC. Lo mismo vale para `fin`. Un corte que empieza el 31 de diciembre a las 20:00 en Colombia queda con `mes = 2027-01`.

### Edición (`GET` y `POST /admin/cortes/{corte_id}`)

- **CA-02.8** Dado un corte editable (CA-02.10), cuando se abre `GET /admin/cortes/{corte_id}`, entonces la respuesta es 200 con el formulario lleno con sus datos, con las horas en hora de Colombia.
- **CA-02.9** Dado un corte editable y un formulario válido (mismas reglas de CA-02.6), cuando se envía `POST /admin/cortes/{corte_id}`, entonces:
  - se actualizan `servicio`, `barrios`, `inicio`, `fin`, `descripcion`, `fuente_url` y `mes`; `corte_id`, `creado_por` y `estado` no cambian;
  - se borra el horario anterior si existe (si Scheduler ya lo borró, no es un error) y se crea uno nuevo con las reglas de CA-02.5, con el mismo nombre;
  - si cambiaron `barrios`, `inicio` o `fin`, se encola un único `{"version": 1, "tipo": "aviso", "corte_id": …}`; si solo cambiaron `servicio`, `descripcion` o `fuente_url`, no se encola nada (decisión 6);
  - la respuesta es 303 a `/admin`.

  Con un formulario inválido, la respuesta es 422 como en CA-02.6, y el corte y su horario no cambian.

### Cortes que no se pueden tocar

- **CA-02.10** Un corte es editable si está `programado` y su `inicio` no ha pasado, y es cancelable si está `programado` y su `fin` no ha pasado. Dado un `corte_id` que no existe, cuando se abre o se envía cualquiera de las rutas de edición o cancelación, entonces la respuesta es 404 con una página en español. Dado un corte que existe pero no es editable (para editar) o no es cancelable (para cancelar), la respuesta es 409 con una página que explica por qué (cancelado, ya empezó o ya terminó), y no cambia nada ni se encola nada.

### Cancelación (`POST /admin/cortes/{corte_id}/cancelar`)

- **CA-02.11** Dado un corte cancelable (CA-02.10), cuando se envía `POST /admin/cortes/{corte_id}/cancelar`, entonces el corte pasa a `estado = cancelado`, se borra su horario si existe (si ya no existe, no es un error), se encola un único `{"version": 1, "tipo": "cancelacion", "corte_id": …}` y la respuesta es 303 a `/admin`.

### Errores y seguridad

- **CA-02.12** Dado que falla DynamoDB, SQS o Scheduler en cualquier ruta de `/admin`, cuando se procesa la petición, entonces la respuesta es 503 con una página en español que pide intentar de nuevo, y se registra el error con la operación de AWS que falló (con un error de conexión, que no trae operación, se registra el tipo de error). Los pasos van en este orden: guardar el corte, crear o borrar el horario y encolar el mensaje. Si falla un paso, los anteriores quedan hechos y no se deshacen (ver "Reglas").
- **CA-02.13** Dado un `POST` a una ruta de `/admin` con encabezado `Origin` distinto del origen de `URL_PUBLICA`, cuando se procesa, entonces la respuesta es 403 y no cambia nada. Sin encabezado `Origin`, la petición sigue.
- **CA-02.14** En las rutas de `/admin`, ningún log contiene un correo completo: el del administrador que hace la operación (en el registro, `creado_por`) aparece enmascarado (`s***@dominio.com`), igual que en F01 (CA-01.15). Cada registro, edición o cancelación deja una línea de log con `corte_id`, servicio y número de barrios, que sirve para la métrica "cortes publicados" de S5-04.

## Reglas y validaciones

- Nombres del glosario y contratos de `specs/02-arquitectura.md` tal cual: tabla `avisacorte-cortes` (índice `por-mes`), cola `avisacorte-avisos`, mensajes `aviso`, `recordatorio` y `cancelacion`, variables `SCHEDULER_GRUPO`, `SCHEDULER_ROL_ARN` y `HORAS_RECORDATORIO`.
- `corte_id` es un ULID generado por la app.
- Las horas se ingresan y se muestran en hora de Colombia (UTC−5, sin horario de verano, como en `app/horarios.py`) y se guardan en UTC (invariante 8). El formulario usa campos `datetime-local`.
- `barrios` es una lista de `barrio_id` del catálogo, sin repetidos y sin más límite que el catálogo: un anuncio de EMCALI puede afectar decenas de barrios.
- El horario de recordatorio tiene un nombre fijo por corte (`avisacorte-recordatorio-<corte_id>`, 50 caracteres, dentro del límite de 64 de Scheduler). Como Scheduler lo borra al ejecutarse y la app lo borra antes de crearlo otra vez, reusar el nombre no da `ConflictException` (X-04).
- Si el recordatorio ya se envió y luego se edita el corte con un `inicio` más lejano, se crea un horario nuevo y llega un segundo recordatorio. Se acepta.
- F02 no envía correos (invariante 3): solo guarda, encola y programa. F03 lee los datos actuales del corte al procesar cada mensaje, así que un recordatorio de un corte editado usa las horas nuevas, y uno de un corte cancelado no envía nada (CA-03.4).
- Estados parciales aceptados por el orden de CA-02.12: si falla la cola después de guardar, el corte queda sin `aviso` (y con su horario); si falla Scheduler, el corte queda sin horario en Scheduler y sin `aviso` (su atributo `horario` ya nombra el horario, que no existe; borrarlo después no es un error). Al editar, si falla borrar el horario queda el anterior; si falla crearlo, el corte queda sin horario. Al cancelar, si falla la cola el corte queda cancelado sin `cancelacion`. El administrador ve el corte en la lista y puede cancelarlo y registrarlo otra vez. No se agregan reintentos ni transacciones en el prototipo.
- Los formularios de `/admin` no usan el manejador global de `RequestValidationError` de F01 (422 en JSON): leen los campos como texto, validan en la ruta y responden HTML (CA-02.6). Los errores de AWS se capturan en la clase de ruta del router de `/admin` (`RutaAdmin`), que responde la página 503 del panel; las páginas públicas tienen la suya (CA-01.17).
- Si un administrador edita un corte y otro lo cancela casi al mismo tiempo, la edición puede volver a crear el horario y encolar un `aviso` después de la `cancelacion`. Se acepta: F03 lee el corte al procesar cada mensaje y no debe enviar nada de un corte `cancelado` (lo cubre CA-03.5).
- Para la demo (criterio de éxito 3): con `HORAS_RECORDATORIO=1`, un corte registrado con inicio dentro de 1 hora y 5 minutos dispara su recordatorio a los 5 minutos.

## Dependencias

- Infraestructura (I03, tareas de Carlos, todas hechas al 2026-12-20):
  - tabla `avisacorte-cortes` con índice `por-mes` (CA-I03.2, S2-04);
  - grupo de horarios `avisacorte` y rol `avisacorte-scheduler` que solo escribe en la cola (CA-I03.7, S3-04);
  - pool de Cognito `avisacorte-admins` y regla `/admin*` del ALB (CA-I03.8, CA-I03.10, S3-04 y S4-01);
  - en el rol de la tarea web (CA-I03.12): escritura y lectura en `avisacorte-cortes` y su índice, `scheduler:CreateSchedule` y `scheduler:DeleteSchedule` sobre los horarios del grupo `avisacorte`, `iam:PassRole` solo sobre `avisacorte-scheduler`, y `sqs:SendMessage` en la cola.
- En local: tablas y cola de `docker compose` (F00), y el adaptador de horarios que escribe en el log.
- F01: catálogo en memoria (CA-01.14), lista de barrios por comuna y enmascarado de correos.
- F03: procesa `aviso`, `recordatorio` y `cancelacion` (implementado).
- F04: reutiliza la lectura por `por-mes`.
- Al planificar hay que:
  - actualizar `specs/02-arquitectura.md`: la ruta `GET /admin/cortes/{corte_id}`, los códigos 303, 401, 403, 404, 409, 422 y 503 de `/admin`, el formato del formulario, el nombre del horario, `ActionAfterCompletion = DELETE` y que `horario` y `fuente_url` pueden faltar;
  - decidir la dependencia nueva `python-multipart` (formularios de FastAPI);
  - comprobar que moto acepta `ActionAfterCompletion` y `delete_schedule`;
  - decidir cómo se genera el ULID (biblioteca estándar o una dependencia).

## Decisiones

1. (X-04) Los horarios llevan `ActionAfterCompletion = DELETE`, y al editar se borra y se vuelve a crear el horario con el mismo nombre (CA-02.5, CA-02.9).
2. Un corte que ya empezó no se edita; uno que ya terminó no se cancela (CA-02.10).
3. `fuente_url` es opcional; `descripcion` es obligatoria y tiene un máximo de 500 caracteres (CA-02.6).
4. Sin transacciones ni reintentos entre DynamoDB, Scheduler y SQS; los estados parciales se corrigen a mano (CA-02.12).

Las decisiones 1 a 4 se aprobaron con la spec (Sam, 2026-12-07). Las siguientes también las tomó Sam el 2026-12-07:

5. La app no verifica la firma de `x-amzn-oidc-data`: decodifica la carga y confía en que solo el ALB llega a la tarea (invariante 5: el grupo de seguridad solo acepta tráfico del ALB) y en que toda ruta `/admin` pasa por la regla `/admin*`, que autentica con Cognito y pone el encabezado. Riesgo aceptado: si alguien llega a `/admin` sin pasar por esa regla, puede inventar el encabezado. Verificar la firma (ES256, llave pública del ALB, campo `signer`) es trabajo futuro.
6. (X-03, parte de F02) Al editar un corte se encola otra vez el mismo mensaje `aviso` si cambian `barrios`, `inicio` o `fin` (CA-02.9). El contrato de mensajes no cambia. Los suscriptores de barrios que se quitaron no se enteran.
7. Se comprueba `Origin` en los `POST` de `/admin` contra CSRF (CA-02.13).

Precisiones tras el primer `/verificar` (2026-12-08, F02-T17), sin cambio de comportamiento: redacción de CA-02.12 (errores de conexión) y CA-02.14 (correo de quien hace la operación), estados parciales al editar y cancelar, captura de errores en `RutaAdmin`, peticiones fabricadas en "Fuera" y la carrera entre editar y cancelar. Las reglas de F02-T15 (fecha fuera de rango, saltos de línea y forma del `corte_id`) están en `02-arquitectura.md`.

## Preguntas abiertas

Ninguna.
