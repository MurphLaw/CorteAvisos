# F03 · Plan técnico

Spec: `spec.md` (estado: Implementada) · Fecha: 2026-12-13

## Enfoque

Todo vive en `lambda/notificador/` y solo usa la biblioteca estándar y boto3 (CA-00.17). No se importa nada de `app/`: los tokens y el formato de fechas tienen su propia copia, con pruebas que las comparan con las de la app.

El `handler` de F00 se mantiene: un lote entra, cada registro se procesa por separado y los que fallan van a `batchItemFailures`. Lo que cambia:

- **Dependencias en un solo objeto.** `Dependencias` reúne los clientes de DynamoDB y SQS, la URL de la cola, los nombres de las tablas, la clave de tokens, el adaptador de correo, `URL_PUBLICA`, el ritmo de envío y el reloj. `desde_entorno()` la arma leyendo `os.environ` (y SSM en `prod`). El `handler` la construye una sola vez por contenedor, en la primera invocación, y la guarda en una variable del módulo. Las pruebas y `notificador-local` la inyectan. Así, importar `notificador.handler` en las pruebas no lee SSM ni exige variables de `prod`.
- **Manejadores por tipo.** `MANEJADORES` pasa de `Callable[[dict], None]` a `Callable[[dict, Dependencias], None]`. Hay tres: `confirmacion`, `fan_out` (para `aviso`, `recordatorio` y `cancelacion`) y `correo`. La variable global `CORREO` de F00 desaparece: el adaptador va dentro de `Dependencias`.
- **Validación antes de despachar.** `procesar` revisa que el cuerpo sea JSON, que `version` sea el entero 1 y que el `tipo` tenga manejador. Cada manejador revisa sus campos. Un mensaje inválido lanza `MensajeInvalido` con el motivo. Cualquier excepción, inválido o fallo de AWS, deja el mensaje como fallido; SQS lo reintenta y, al tercer intento, pasa a la DLQ (decisiones 2 y 3).
- **Lectura del corte en cada mensaje.** El fan-out y el envío leen el corte con `GetItem`. Si está `cancelado`, no se envía `aviso` ni `recordatorio`; si sigue `programado`, no se envía `cancelacion` (CA-03.5 y CA-03.10).
- **Ritmo.** `Ritmo` guarda el momento del último envío y, antes de cada uno, duerme lo que falte para `1 / CORREOS_POR_SEGUNDO`. Vive en `Dependencias`, así que el espacio se respeta también entre invocaciones del mismo contenedor. El reloj y la espera se inyectan en las pruebas.

Se respetan el invariante 3 (solo la Lambda llama a SES), el 8 (fechas en UTC, se muestran en hora de Colombia) y la regla de no hacer `Scan`: las suscripciones se leen con `Query` por `barrio_id` y los barrios con `BatchGetItem`.

Precisión sobre CA-03.14 y CA-03.15: "cuando la Lambda arranca" se implementa como la primera invocación de cada contenedor, antes de procesar su primer mensaje. Si falta una variable, esa invocación falla con un error que la nombra, y el lote vuelve a la cola. No se hace la lectura al importar el módulo, porque las pruebas importan `notificador.handler` sin entorno de `prod`.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `lambda/notificador/tokens.py` (nuevo) | Copia de `app/tokens.py` (formato, firma y verificación). La Lambda solo usa `firmar_confirmacion` y `firmar_baja`, pero se copia el módulo entero para que la prueba de interoperabilidad compare las dos copias completas | CA-03.3, CA-03.9, CA-03.13 |
| `lambda/notificador/fechas.py` (nuevo) | `HORA_COLOMBIA`, `desde_texto_utc`, `para_mostrar` (copia de `app/fechas.py`: `3 de diciembre de 2026, 8:00 a. m.`) y `dia_para_asunto` (`3 de diciembre`, día del inicio en hora de Colombia) | CA-03.9 |
| `lambda/notificador/textos.py` (nuevo) | Funciones puras que devuelven `(asunto, texto)`: `correo_confirmacion(nombres, enlace)` y `correo_corte(plantilla, corte, nombres, enlace_baja)`. `lugar(nombres)`: "San Fernando", "San Fernando y El Ingenio" o "San Fernando y 4 barrios más". `SERVICIOS = {"agua": "agua", "energia": "energía"}`. La fuente aparece solo si existe | CA-03.3, CA-03.9 |
| `lambda/notificador/datos.py` (nuevo) | `Corte` (dataclass con los campos de la tabla que usan los correos: `corte_id`, `servicio`, `barrios`, `inicio`, `fin`, `descripcion`, `estado` y `fuente_url`) y tres lecturas con el cliente de bajo nivel, como en `app/`: `obtener_corte(corte_id) -> Corte \| None` (`GetItem`); `nombres_de_barrios(ids) -> list[str]` (`BatchGetItem` en grupos de 100, reintenta `UnprocessedKeys`, conserva el orden y usa el `barrio_id` si el barrio no está); `confirmados(barrio_id) -> list[str]` (`Query` paginado por `barrio_id`, solo `estado = confirmada`) | CA-03.3, CA-03.4, CA-03.6, CA-03.9 |
| `lambda/notificador/dependencias.py` (nuevo) | `Dependencias` y `desde_entorno(entorno, ssm=None)`. Lee `APP_ENV` (si falta, `prod`), `AWS_REGION`, `TABLA_BARRIOS`, `TABLA_SUSCRIPCIONES` y `TABLA_CORTES` (con los nombres de la arquitectura por defecto), `COLA_AVISOS_URL`, `URL_PUBLICA`, `CORREOS_POR_SEGUNDO` (número mayor que 0, 1 por defecto) y, solo en local, `DYNAMODB_ENDPOINT` y `SQS_ENDPOINT`. `COLA_AVISOS_URL` es obligatoria siempre. En `prod` exige además `URL_PUBLICA`, `PARAM_CLAVE_TOKENS` y `REMITENTE`, y lee el parámetro de SSM una vez, descifrado, como texto UTF-8. En local usa `CLAVE_LOCAL`, igual a la de `app/clave.py`, y `URL_PUBLICA` por defecto es `http://localhost:8080`, como en la app. Un error de configuración (`ErrorConfiguracion`) nombra la variable | CA-03.12, CA-03.14, CA-03.15 |
| `lambda/notificador/correo.py` | `Ritmo(por_segundo, reloj=time.monotonic, dormir=time.sleep)` con `esperar_turno()`. `correo_desde_entorno(entorno=None)` acepta el entorno que recibe `desde_entorno` (sin argumento sigue leyendo `os.environ`) | CA-03.12, CA-03.15 |
| `lambda/notificador/manejadores.py` (nuevo) | `MensajeInvalido`. `confirmacion(mensaje, deps)`: valida `email` y `barrios` (lista no vacía de textos), lee los nombres, firma el token con `t` = ahora, envía y registra la línea de envío. `fan_out(mensaje, deps)`: valida `corte_id`; sin corte lanza `CorteInexistente` (CA-03.7); revisa el estado (CA-03.5); une los `confirmados` de cada barrio sin repetidos y en orden estable; encola con `SendMessageBatch` de 10 en 10; si alguna entrada vuelve en `Failed`, lanza un error (CA-03.8); registra `corte_id`, tipo y número de destinatarios. `correo(mensaje, deps)`: valida `plantilla`, `corte_id` y `email`; lee el corte (sin corte, CA-03.7); si el estado no corresponde a la plantilla, registra y termina sin enviar (CA-03.10); si corresponde, lee los nombres, firma el token de baja, espera su turno, envía y registra | CA-03.2 a CA-03.12, CA-03.16 |
| `lambda/notificador/handler.py` | `MANEJADORES` con los cinco tipos. `procesar(registro, deps)` valida JSON, `version` y `tipo` (CA-03.1) y registra el motivo con el `messageId`, sin el cuerpo. Para fallos de AWS registra el tipo de error y la operación (`ClientError.operation_name`). `handler(event, context)` arma `Dependencias` en la primera invocación | CA-03.1, CA-03.2, CA-03.11, CA-03.15, CA-03.16 |
| `lambda/notificador/local.py` | `preparar()` arma `Dependencias.desde_entorno` (local) en vez de fijar `CORREO`, y `una_vuelta` las pasa al `handler` | CA-03.15, CA-03.17 |
| `docker-compose.yml` | `notificador-local`: `URL_PUBLICA=http://localhost:8080`, `CORREOS_POR_SEGUNDO=10` y `depends_on` de `inicializar` (necesita las tablas). Las variables de DynamoDB ya están en el bloque común | CA-03.17 |
| `tests/notificador/` | Pruebas nuevas por módulo (ver "Pruebas"). Las de CA-00.13 y CA-00.15 que usan `aviso` como "tipo sin manejador" pasan a usar un tipo desconocido, porque `aviso` ya tiene manejador | CA-00.13, CA-00.15 |
| `README.md` | Procedimiento de punta a punta en local (CA-03.17) | CA-03.17 |
| `specs/02-arquitectura.md` | Se actualiza con este plan (ver "Contratos usados") | — |

## Contratos usados

- **Mensajes**: los cinco de `02-arquitectura.md`, sin cambios (decisión 7). La Lambda los produce (`correo`) y los consume todos.
- **Tablas**: lectura de `avisacorte-cortes` (`GetItem`), `avisacorte-suscripciones` (`Query` por `barrio_id`) y `avisacorte-barrios` (`BatchGetItem`). No escribe en ninguna.
- **Tokens**: formato y enlaces de la sección "Tokens de confirmación y baja", sin cambios.
- **Variables de entorno**: nueva `CORREOS_POR_SEGUNDO` (decisión 8). La Lambda usa además `TABLA_BARRIOS`, `TABLA_SUSCRIPCIONES`, `TABLA_CORTES`, `COLA_AVISOS_URL` y `URL_PUBLICA`, que ya existían para la app.
- **Cambios en `02-arquitectura.md`, en este mismo cambio**: fila de `CORREOS_POR_SEGUNDO`; columna de uso que indica qué variables lee la Lambda; sección "Correos" con los asuntos y el contenido; en "Desarrollo local", que `notificador-local` lee las tablas y cuáles variables recibe.

## Infraestructura necesaria

Nada de esto existe todavía (ROADMAP.md). Bloquea la verificación en AWS (F03-T14), no las tareas de código, que se prueban con moto y en `docker compose`.

| Recurso | Spec y criterio | Tarea | Estado |
| --- | --- | --- | --- |
| Identidad de SES verificada y buzones de la demo verificados mientras siga el sandbox | I02, CA-I02.1 y CA-I02.3 | S1-05 (Carlos) | Pendiente desde la semana 1 |
| Tablas `avisacorte-cortes`, `avisacorte-suscripciones` y `avisacorte-barrios` con datos | I03, CA-I03.2; X-10 | S2-04 (Carlos) | Pendiente |
| Parámetro `/avisacorte/clave-tokens` | I03, CA-I03.3 | S2-04 (Carlos) | Pendiente |
| Cola y DLQ (3 recepciones); visibilidad al menos 6 veces el timeout de la Lambda | I03, CA-I03.5 | S3-04 (Carlos) | Pendiente |
| Lambda con lotes de 10, `ReportBatchItemFailures`, concurrencia reservada 1, **timeout de 30 segundos** y variables de entorno | I03, CA-I03.6 (**se propone agregar el timeout**) | S3-04 (Carlos) | Pendiente |
| Rol de la Lambda con los permisos de la spec | I03, CA-I03.12 (**se propone detallar los permisos**) | S3-04 (Carlos) | Pendiente |
| Empaquetado del zip con `notificador/` en la raíz y handler `notificador.handler.handler` | I04, CA-I04.4; X-07 | S4-03 (Sam) | Pendiente |

Los dos ajustes a I03 son propuestas para Carlos: este plan no cambia su spec.

## Pruebas

Todas en `tests/notificador/`, con moto para DynamoDB, SQS, SES y SSM. Las tablas se crean con el mismo script de `scripts/local/inicializar` que usa la app.

| Criterio | Prueba | Qué se simula |
| --- | --- | --- |
| CA-03.1 | Lote con cuerpo no JSON, `version` 2, `version` ausente, `version: true` y `tipo` desconocido, más un mensaje válido: solo los inválidos fallan; el log tiene el `messageId` y el motivo, y no el cuerpo | Manejador falso para el válido |
| CA-03.2 | Cada tipo sin uno de sus campos, `barrios` vacío o con algo que no es texto, `plantilla` desconocida: falla con el motivo | — |
| CA-03.3 | Correo de confirmación: asunto, nombres de los barrios, enlace con `URL_PUBLICA`, línea de "si no fuiste tú"; el token del enlace lo acepta `app.tokens.verificar` con `t` = ahora | moto SES; correo capturado con un adaptador falso |
| CA-03.4 | Corte con 3 barrios y 23 suscriptores (uno en dos barrios, otros `pendiente`): 22 `correo` en la cola con su forma exacta, en 3 llamadas de `SendMessageBatch`; `Query` paginado con más de una página | moto DynamoDB y SQS; espía sobre el cliente de SQS |
| CA-03.5 | `aviso` y `recordatorio` de un corte `cancelado`, y `cancelacion` de uno `programado`: cola vacía y una línea de log | moto |
| CA-03.6 | Barrios sin suscriptores o solo con `pendiente`: cola vacía, mensaje procesado | moto |
| CA-03.7 | `aviso` y `correo` con `corte_id` inexistente: fallido y línea de error | moto |
| CA-03.8 | `SendMessageBatch` con una entrada en `Failed` y `Query` que lanza `ClientError`: el mensaje falla y los `correo` ya encolados siguen en la cola | Doble del cliente de SQS; `botocore.stub.Stubber` o doble para DynamoDB |
| CA-03.9 | Texto y asunto de las tres plantillas con 1, 2 y 5 barrios; servicio `energia` → "energía"; con y sin fuente; enlace de baja que acepta `app.tokens.verificar`; remitente `REMITENTE` en moto SES | moto SES |
| CA-03.10 | `correo` de `aviso` y `recordatorio` de un corte `cancelado`: no se envía, procesado | Adaptador de correo falso |
| CA-03.11 | Lote de 3 `correo`, SES rechaza el segundo: solo ese en `batchItemFailures`, los otros dos enviados una vez | Adaptador de correo que lanza `ClientError` |
| CA-03.12 | Con `CORREOS_POR_SEGUNDO=1` y reloj falso, tres envíos seguidos duermen lo que falta; con `CORREOS_POR_SEGUNDO=2`, medio segundo; valor 0, negativo o no numérico da `ErrorConfiguracion` | Reloj y `dormir` falsos |
| CA-03.13 | Firmar con una copia y verificar con la otra, en los dos sentidos, para `confirmar` y `baja`; otra clave no se acepta; `CLAVE_LOCAL` es igual en las dos | — |
| CA-03.14 | En `prod`: lee SSM una sola vez aunque haya varias invocaciones; sin `PARAM_CLAVE_TOKENS`, `REMITENTE`, `COLA_AVISOS_URL` o `URL_PUBLICA`, el error nombra la variable. En local: no llama a SSM | moto SSM; contador de llamadas |
| CA-03.15 | En `prod`, después de la primera invocación, el adaptador es `CorreoSES`; `notificador-local` usa `CorreoLocal` | moto |
| CA-03.16 | En las pruebas de CA-03.3, CA-03.4, CA-03.9 y CA-03.11: el log no contiene el correo completo ni el token, y sí la línea del fan-out y la del envío | `caplog` |
| CA-03.17 | Verificación manual en `docker compose` (F03-T10) | — |
| CA-03.18 | Verificación manual en AWS (F03-T14) | — |

La copia de fechas se prueba con los mismos ejemplos que `tests/test_fechas.py`, y una prueba compara `para_mostrar` de las dos copias en varias fechas.

## Riesgos

- **Correos repetidos.** Un fallo a mitad del fan-out repite los `correo` ya encolados (decisión 4). Con pocos suscriptores en la demo, el impacto es bajo.
- **Cuota de SES.** Con la cuota del sandbox, un aviso a muchos suscriptores tarda: 1 correo por segundo. Para la demo, con 2 o 3 buzones, llega en segundos (criterio de éxito 2). Si SES sale del sandbox, se sube `CORREOS_POR_SEGUNDO` y la concurrencia reservada.
- **Destinatarios no verificados en sandbox.** SES rechaza el envío y el `correo` termina en la DLQ. Antes de la demo hay que verificar los buzones (CA-I02.3).
- **Copias que se separan.** Tokens y fechas tienen dos copias; las pruebas de CA-03.13 y de fechas fallan si cambian por separado.
- **El primer error de configuración en AWS se ve tarde.** Si falta una variable, cada invocación falla y los mensajes van a la DLQ. Se nota en los logs de la Lambda y en la alarma de la DLQ (I05).
- **Plazo.** F03 arranca en la semana 4 y es requisito del hito H2: sin ella no sale ningún correo.
