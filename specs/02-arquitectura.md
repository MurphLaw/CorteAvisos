# Arquitectura y contratos

Fuente del diseño completo: documento "Alertas de cortes de agua y luz en Cali — Diseño en AWS". Este archivo es la versión que el código debe respetar. Si cambia algo aquí, se actualiza en el mismo commit que el código.

## Componentes

| Componente | Servicio de AWS | Responsable de crearlo | Spec |
| --- | --- | --- | --- |
| Servicio web (páginas, API, `/admin`) | ECS Fargate + ECR | Código: Sam · Infra: Carlos | F01, F02, F04, I03 |
| Entrada HTTPS y login de `/admin` | ALB + ACM + Cognito | Carlos | I02, I03 |
| Datos | DynamoDB on-demand | Carlos (tablas) · Sam (acceso) | I03 |
| Cola de avisos y DLQ | SQS estándar | Carlos | I03 |
| Notificador | Lambda (Python 3.12) | Código: Sam · Infra: Carlos | F03, I03 |
| Recordatorios | EventBridge Scheduler | Código: Sam · Rol y grupo: Carlos | F02, F03, I03 |
| Correo | SES (identidad `cortes.femride-demo.com`) | Carlos | I02 |
| DNS | Route 53 (zona existente) | Carlos | I02 |
| Observabilidad | CloudWatch | Carlos | I05 |
| Despliegue | GitHub Actions + rol OIDC | Sam y Carlos | I04 |

## Flujos

1. **Suscripción**: `POST /api/suscripciones` → guarda pares barrio–correo `pendiente` → encola `confirmacion` → la Lambda envía el correo con el enlace firmado → `GET /confirmar?token=…` → `confirmada`.
2. **Publicación de corte** (F02): `POST /admin/cortes` → guarda el corte → si `inicio − HORAS_RECORDATORIO` está al menos 1 minuto en el futuro, crea el horario único `avisacorte-recordatorio-<corte_id>` con `at(inicio − HORAS_RECORDATORIO)` en `America/Bogota`, destino la cola, mensaje `recordatorio` y `ActionAfterCompletion = DELETE` → encola `aviso`. Si un paso falla, los anteriores no se deshacen.
   - **Edición**: guarda los cambios → borra el horario (si ya no existe, no es un error) y lo crea otra vez con las mismas reglas → encola `aviso` solo si cambiaron los barrios, el inicio o el fin.
   - **Cancelación**: `estado = cancelado` → borra el horario → encola `cancelacion`.
3. **Fan-out**: la Lambda recibe `aviso`, `recordatorio` o `cancelacion` → consulta los suscriptores confirmados de cada barrio → deduplica → encola un `correo` por destinatario, en lotes de 10.
4. **Envío**: la Lambda recibe `correo` → SES. Tras 3 recepciones fallidas, el mensaje pasa a la DLQ.
5. **Consulta pública**: `GET /` y `GET /cortes?barrio=…` leen el índice por mes de la tabla `cortes`.

## Rutas HTTP

| Método y ruta | Quién | Respuesta |
| --- | --- | --- |
| `GET /` | Público | HTML con el formulario de suscripción (F01) y, después, los próximos cortes con un selector de barrio (formulario `GET` a `/cortes`, F04); 503 si falla DynamoDB |
| `GET /cortes?barrio=<barrio_id>` | Público | HTML con los próximos cortes del barrio (F04). Un `barrio` que no está en el catálogo da 200 con un aviso, sin consultar DynamoDB; sin `barrio` o vacío, 303 a `/`; 503 si falla DynamoDB |
| `POST /api/suscripciones` | Público | Cuerpo JSON `{"email": "…", "barrios": ["<barrio_id>", …]}` (1 a 5 barrios distintos). 202 con `{"mensaje": "Revisa tu correo"}`; 422 con `{"mensaje": "<motivo>"}` si los datos no son válidos; 503 con `{"mensaje": …}` si fallan DynamoDB o SQS |
| `GET /confirmar?token=…` | Público | HTML: 200 confirmada; 404 si ya no hay suscripciones que confirmar; 400 si el enlace no es válido; 503 si falla DynamoDB |
| `GET /baja?token=…` | Público | HTML: 200 baja confirmada (también si se repite); 400 si el enlace no es válido; 503 si falla DynamoDB |
| `GET /admin` | Admin (Cognito en el ALB) | HTML con los cortes del mes actual y del siguiente (UTC) y el formulario de corte nuevo |
| `POST /admin/cortes` | Admin | Formulario (abajo). 303 a `/admin`; 422 con el formulario, los errores y los valores escritos |
| `GET /admin/cortes/{corte_id}` | Admin | HTML con el formulario de edición; 404 si no existe; 409 si no es editable |
| `POST /admin/cortes/{corte_id}` | Admin | Edita un corte. 303 a `/admin`; 422 como al crear; 404; 409 si no es editable |
| `POST /admin/cortes/{corte_id}/cancelar` | Admin | Cancela un corte. 303 a `/admin`; 404; 409 si no es cancelable |
| `GET /health` | ALB | 200 `{"estado": "ok"}` |

En `/admin` (F02):

- **Identidad**: la app lee `email` de la carga del JWT del encabezado `x-amzn-oidc-data` que agrega el ALB, sin verificar la firma (decisión 5 de F02). En `prod`, sin encabezado o con uno ilegible, la respuesta es 401. En local (`APP_ENV=local`) usa el administrador simulado `admin@avisacorte.local`. La regla `/admin*` del ALB debe pedir el alcance `openid email`.
- **Origen**: un `POST` con encabezado `Origin` distinto del origen de `URL_PUBLICA` (también `null`) da 403. Por eso las páginas de `/admin` usan la política de referrer `same-origin`; las públicas usan `no-referrer`.
- **Formulario de corte** (`application/x-www-form-urlencoded`): `servicio` (`agua` o `energia`), `barrios` (uno o varios `barrio_id`, repetible), `inicio` y `fin` en hora de Colombia sin zona (`2026-12-10T08:00`), `descripcion` (1 a 500 caracteres; cada salto de línea cuenta como uno, aunque el navegador lo envíe como `\r\n`) y `fuente_url` (opcional, `http://` o `https://`, hasta 500 caracteres). Una fecha que en UTC se sale del rango (año 10000) es un formato inválido (422).
- **`corte_id` en la ruta**: solo se busca si tiene hasta 26 mayúsculas o dígitos, como un ULID; si no, da 404 sin leer DynamoDB, que rechaza con error las claves de más de 2048 bytes.
- **Errores**: 503 en HTML si fallan DynamoDB, SQS o Scheduler.
- **Editable y cancelable**: un corte es editable si está `programado` y su `inicio` no ha pasado, y cancelable si está `programado` y su `fin` no ha pasado.

La consulta pública (F04) muestra los cortes `programado` cuyo `fin` aún no pasa. Los lee con una `Query` al índice `por-mes` por cada uno de tres meses en UTC (anterior, actual y siguiente), porque un corte puede empezar en un mes y terminar en el siguiente. Filtra por estado, `fin` y barrio en memoria, y ordena por `inicio` y `corte_id`. No aparecen los cortes que empiezan después del mes siguiente, ni los que empezaron antes del mes anterior y todavía no terminan.

El catálogo de barrios se lee de `avisacorte-barrios` con un `Scan` paginado, una sola vez por proceso, y queda en memoria (F01, CA-01.14). Es la única excepción a la regla de no hacer `Scan` (ADR-0006, aceptado por Sam y por Carlos).

## Tokens de confirmación y baja

Los firma la app (pruebas) y la Lambda (correos), y los verifica la app en `/confirmar` y `/baja` (F01, CA-01.10 y CA-01.11).

- Formato: `<carga>.<firma>`, ambos en base64url sin relleno.
- Carga: JSON con `p` (`confirmar` o `baja`), `e` (correo normalizado), `b` (lista de `barrio_id`, solo para `confirmar`) y `t` (emitido, segundos epoch como número **entero**, sin decimales, solo para `confirmar`; por ejemplo `int(time.time())`).
- Firma: HMAC-SHA256 de la carga (los bytes en base64url) con la clave del parámetro `PARAM_CLAVE_TOKENS`, comparada en tiempo constante. La clave es el valor descifrado del parámetro tal cual, como texto UTF-8 y sin decodificarlo (el parámetro guarda 32 bytes aleatorios en base64; nadie los pasa de base64 a bytes).
- Vigencia: `confirmar`, 48 h desde `t`; `baja`, no vence.
- Enlaces en los correos: `URL_PUBLICA + "/confirmar?token=" + token` y `URL_PUBLICA + "/baja?token=" + token`.
- La app y la Lambda leen la misma clave de `PARAM_CLAVE_TOKENS`.
- Solo biblioteca estándar. La app tiene `app/tokens.py` y la Lambda su propia copia, con una prueba que verifica que ambas producen y aceptan los mismos tokens.
- La carga no va cifrada: el token no se escribe en los logs.

## Mensajes en la cola `avisacorte-avisos`

Todos llevan `"version": 1`.

```json
{"version": 1, "tipo": "confirmacion", "email": "ana@ejemplo.com", "barrios": ["san-fernando", "el-ingenio"]}
{"version": 1, "tipo": "aviso", "corte_id": "01JD…"}
{"version": 1, "tipo": "recordatorio", "corte_id": "01JD…"}
{"version": 1, "tipo": "cancelacion", "corte_id": "01JD…"}
{"version": 1, "tipo": "correo", "plantilla": "aviso", "corte_id": "01JD…", "email": "ana@ejemplo.com"}
```

`plantilla` toma los valores `aviso`, `recordatorio` o `cancelacion`.

`aviso` sale al registrar un corte y al editar sus barrios o sus fechas (F02). `recordatorio` lo envía Scheduler a la cola. `cancelacion` sale al cancelar.

La Lambda (F03) los procesa así:

- Un mensaje que no es JSON, sin `"version": 1`, con un `tipo` desconocido o sin un campo del contrato se reporta como fallido y termina en la DLQ al tercer intento.
- `aviso`, `recordatorio` y `cancelacion` leen el corte en cada mensaje. Un `aviso` o `recordatorio` de un corte `cancelado`, o una `cancelacion` de uno `programado`, no produce `correo`. Un `corte_id` inexistente termina en la DLQ.
- `correo` vuelve a leer el corte y no envía `aviso` ni `recordatorio` si ya está `cancelado`.

## Correos (F03)

Solo texto plano, en español, desde `REMITENTE`. La Lambda los envía de uno en uno, con al menos `1 / CORREOS_POR_SEGUNDO` segundos entre envíos.

| Plantilla | Asunto | Contenido |
| --- | --- | --- |
| `confirmacion` | Confirma tu suscripción a AvisaCorte | Nombres de los barrios, enlace de confirmación, aviso de que puede ignorarse |
| `aviso` | Corte de agua en San Fernando el 3 de diciembre | Servicio, barrios del corte, inicio y fin en hora de Colombia, descripción, fuente si existe, enlace de baja |
| `recordatorio` | Recordatorio: corte de agua en San Fernando el 3 de diciembre | Igual que `aviso` |
| `cancelacion` | Cancelado: corte de agua en San Fernando el 3 de diciembre | Igual que `aviso` |

En el asunto, con dos barrios se nombran los dos ("en San Fernando y El Ingenio") y con tres o más, el primero y cuántos más ("en San Fernando y 4 barrios más"). La fecha es el día del inicio en hora de Colombia. El servicio se escribe "agua" o "energía".

## Tablas de DynamoDB

| Tabla | Clave | Atributos | Índices |
| --- | --- | --- | --- |
| `avisacorte-barrios` | `barrio_id` (S) | `codigo_oficial` (Divipola, 4 dígitos), `nombre`, `comuna`, `tipo` (`barrio`, `sector`) | — |
| `avisacorte-suscripciones` | `barrio_id` (S) + `email` (S) | `estado` (`pendiente`, `confirmada`), `creado_en` | `por-email`: `email` + `barrio_id` |
| `avisacorte-cortes` | `corte_id` (S, ULID) | `servicio`, `barrios` (L), `inicio`, `fin`, `descripcion`, `fuente_url`, `estado` (`programado`, `cancelado`), `horario` (nombre del horario de Scheduler), `creado_por`, `mes` (`YYYY-MM` de `inicio`) | `por-mes`: `mes` + `inicio` |

En AWS, `avisacorte-barrios` se llena con `python3 scripts/cargar_barrios.py datos/barrios.csv` (F05), que Carlos corre en CloudShell. El script usa siempre la región `us-east-1`, valida el CSV con las mismas reglas que en local (`scripts/datos/catalogo.py`), pide escribir `cargar`, escribe con `BatchWriteItem` por `barrio_id` y nunca crea, cambia ni borra tablas. La app lee el catálogo una sola vez por proceso (ADR-0006), así que la carga va antes de crear el servicio web; si se hace después, hay que forzar un despliegue nuevo.

En `avisacorte-cortes`, `fuente_url` y `horario` pueden faltar. `mes` se calcula del `inicio` en UTC. Editar y cancelar son escrituras condicionales (`estado = programado`).

Las fechas (`creado_en`, `inicio`, `fin`) se guardan como texto ISO 8601 en UTC con `Z` y precisión de segundos (`2026-12-06T15:30:00Z`). Con un formato fijo, el orden alfabético coincide con el cronológico, que es lo que necesita el índice `por-mes`.

## Variables de entorno

| Variable | Ejemplo | Uso |
| --- | --- | --- |
| `APP_ENV` | `local` o `prod` | Activa el administrador simulado y los endpoints locales. En la Lambda, `local` usa el correo por log; si falta, se asume `prod` |
| `AWS_REGION` | `us-east-1` | Región única |
| `TABLA_BARRIOS`, `TABLA_SUSCRIPCIONES`, `TABLA_CORTES` | `avisacorte-cortes` | Nombres de tablas (app y Lambda) |
| `COLA_AVISOS_URL` | URL de SQS | Cola de avisos (app y Lambda, que encola los `correo`) |
| `SCHEDULER_GRUPO` | `avisacorte` | Grupo de horarios |
| `SCHEDULER_ROL_ARN` | ARN del rol que usa Scheduler para escribir en la cola | Destino de los recordatorios |
| `PARAM_CLAVE_TOKENS` | `/avisacorte/clave-tokens` | Nombre del parámetro `SecureString` de SSM, que la app y la Lambda leen una vez al arrancar. Con `APP_ENV=local` no se lee: se usa una clave fija de desarrollo, que no es secreta |
| `REMITENTE` | `avisos@cortes.femride-demo.com` | Remitente de SES (solo Lambda) |
| `URL_PUBLICA` | `https://cortes.femride-demo.com` | Enlaces en los correos (Lambda) y origen permitido en `/admin` (app) |
| `CORREOS_POR_SEGUNDO` | `1` | Ritmo máximo de envío de la Lambda; 1 mientras SES esté en sandbox (F03, CA-03.12), o `0.5` (con punto) con el plan B de concurrencia (CA-I03.6: máximo 2 copias en el disparador). Si falta, 1 |
| `HORAS_RECORDATORIO` | `12` | Anticipación del recordatorio; se baja para la demo |
| `DYNAMODB_ENDPOINT`, `SQS_ENDPOINT` | `http://localhost:8000` | Solo en local |

## Despliegue (I04)

Detalle en `specs/infra/I04-entrega-continua.md` y `specs/infra/I04-plan.md`.

| Pieza | Nombre |
| --- | --- |
| Repositorio de ECR | `avisacorte-web`; etiqueta de imagen = SHA completo del commit |
| Task definition | familia `avisacorte-web`, contenedor `web` |
| Servicio | `web` en el clúster `avisacorte` |
| Roles de la tarea web | `avisacorte-web-ejecucion` y `avisacorte-web-tarea` en `/avisacorte/` (confirmados por Carlos, 2026-12-14; los crea en S4-01, parte A) |
| Logs del servicio web | grupo `/ecs/avisacorte-web`, 14 días |
| Entrada | ALB `avisacorte-alb`, target group `avisacorte-web` (health check `/health`, puerto 8080), grupos de seguridad `avisacorte-alb` y `avisacorte-web` |
| Rol de despliegue | `avisacorte-despliegue` en `/avisacorte/`, asumido por OIDC solo desde `main` |
| Zip de la Lambda | `notificador/` en la raíz; handler `notificador.handler.handler`; sin dependencias |

Secreto y variables del repositorio en GitHub (no son variables de entorno de la app):

| Variable | Valor | Para qué |
| --- | --- | --- |
| `ROL_DESPLIEGUE_ARN` (secreto) | ARN del rol de despliegue | Credenciales por OIDC; secreto para que el número de cuenta no salga en los logs públicos |
| `DESPLEGAR_LAMBDA` | `si` | Enciende el trabajo `lambda` de `deploy.yml` |
| `DESPLEGAR_WEB` | `si` | Enciende el trabajo `web` de `deploy.yml` |

El pipeline solo cambia código e imagen. Las variables de entorno, tamaños, roles y triggers son de Carlos.

## Desarrollo local

`docker compose` levanta estos servicios, todos con `APP_ENV=local` (spec F00):

| Servicio | Imagen o comando | Puerto | Para qué |
| --- | --- | --- | --- |
| `dynamodb` | `amazon/dynamodb-local` | 8000 | Tablas locales |
| `elasticmq` | `softwaremill/elasticmq-native`, con `infra/local/elasticmq.conf` | 9324 | Colas `avisacorte-avisos` y `avisacorte-avisos-dlq` (3 recepciones) |
| `inicializar` | `python -m scripts.local.inicializar datos/barrios.csv` (una sola ejecución) | — | Crea tablas e índices y carga barrios |
| `app` | `uvicorn app.main:create_app --factory` | 8080 | Servicio web |
| `notificador-local` | `python -m notificador.local`, con `./lambda` montado | — | Consume la cola y llama al `handler` de la Lambda |

- En local, Scheduler y SES se reemplazan por adaptadores que escriben en el log. El adaptador local de SES lo usa `notificador-local`, así que los correos se ven en su consola.
- La Lambda se prueba con pytest y moto. En local no hay emulación de Lambda: `notificador-local` hace polling a ElasticMQ y llama al mismo `handler`, borrando los mensajes que no quedan en `batchItemFailures`.
- `notificador-local` lee las tablas de DynamoDB Local y encola los `correo` en ElasticMQ, así que arranca después de `inicializar`. Recibe además `URL_PUBLICA=http://localhost:8080` (para que los enlaces de los correos abran la app local) y `CORREOS_POR_SEGUNDO=10`.
- La Lambda depende solo de la biblioteca estándar y de boto3. Lee su configuración de `os.environ`.
- `datos/barrios.csv` va en UTF-8 con encabezado `barrio_id,codigo_oficial,nombre,comuna,tipo`. `barrio_id` es un slug (`^[a-z0-9]+(-[a-z0-9]+)*$`), `codigo_oficial` tiene 4 dígitos, `nombre` y `comuna` no están vacíos y `tipo` es `barrio` o `sector`. Lo genera `scripts/datos/generar_barrios.py` (ver `datos/README.md`) y lo valida `scripts/datos/catalogo.py`, que usan `inicializar` y la carga en AWS (F05).
- El destino de los horarios de Scheduler es el ARN de la cola, derivado de `COLA_AVISOS_URL`.
