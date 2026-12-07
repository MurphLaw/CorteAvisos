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
| Correo | SES (identidad `cortes.tu-dominio.com`) | Carlos | I02 |
| DNS | Route 53 (zona existente) | Carlos | I02 |
| Observabilidad | CloudWatch | Carlos | I05 |
| Despliegue | GitHub Actions + rol OIDC | Sam y Carlos | I04 |

## Flujos

1. **Suscripción**: `POST /api/suscripciones` → guarda pares barrio–correo `pendiente` → encola `confirmacion` → la Lambda envía el correo con el enlace firmado → `GET /confirmar?token=…` → `confirmada`.
2. **Publicación de corte**: `POST /admin/cortes` → guarda el corte → encola `aviso` → si faltan más de 12 h, crea un horario único `at(inicio − 12 h)` cuyo destino es la cola, con el mensaje `recordatorio`.
3. **Fan-out**: la Lambda recibe `aviso`, `recordatorio` o `cancelacion` → consulta los suscriptores confirmados de cada barrio → deduplica → encola un `correo` por destinatario, en lotes de 10.
4. **Envío**: la Lambda recibe `correo` → SES. Tras 3 recepciones fallidas, el mensaje pasa a la DLQ.
5. **Consulta pública**: `GET /` y `GET /cortes?barrio=…` leen el índice por mes de la tabla `cortes`.

## Rutas HTTP

| Método y ruta | Quién | Respuesta |
| --- | --- | --- |
| `GET /` | Público | HTML con los próximos cortes (F04) y el formulario de suscripción (F01); 503 si falla DynamoDB |
| `GET /cortes?barrio=<barrio_id>` | Público | HTML con los próximos cortes del barrio |
| `POST /api/suscripciones` | Público | Cuerpo JSON `{"email": "…", "barrios": ["<barrio_id>", …]}` (1 a 5 barrios distintos). 202 con `{"mensaje": "Revisa tu correo"}`; 422 con `{"mensaje": "<motivo>"}` si los datos no son válidos; 503 con `{"mensaje": …}` si fallan DynamoDB o SQS |
| `GET /confirmar?token=…` | Público | HTML: 200 confirmada; 404 si ya no hay suscripciones que confirmar; 400 si el enlace no es válido; 503 si falla DynamoDB |
| `GET /baja?token=…` | Público | HTML: 200 baja confirmada (también si se repite); 400 si el enlace no es válido; 503 si falla DynamoDB |
| `GET /admin` | Admin (Cognito en el ALB) | HTML con la lista de cortes y el formulario |
| `POST /admin/cortes` | Admin | Crea un corte; redirige a `/admin` |
| `POST /admin/cortes/{corte_id}` | Admin | Edita un corte |
| `POST /admin/cortes/{corte_id}/cancelar` | Admin | Cancela un corte |
| `GET /health` | ALB | 200 `{"estado": "ok"}` |

En `/admin`, la app lee la identidad del encabezado `x-amzn-oidc-data` que agrega el ALB. En local (`APP_ENV=local`) usa un administrador simulado.

El catálogo de barrios se lee de `avisacorte-barrios` con un `Scan` paginado, una sola vez por proceso, y queda en memoria (F01, CA-01.14). Es la única excepción a la regla de no hacer `Scan` (ADR-0006, pendiente del visto bueno de Carlos en X-11).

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

## Tablas de DynamoDB

| Tabla | Clave | Atributos | Índices |
| --- | --- | --- | --- |
| `avisacorte-barrios` | `barrio_id` (S) | `codigo_oficial` (Divipola, 4 dígitos), `nombre`, `comuna`, `tipo` (`barrio`, `sector`) | — |
| `avisacorte-suscripciones` | `barrio_id` (S) + `email` (S) | `estado` (`pendiente`, `confirmada`), `creado_en` | `por-email`: `email` + `barrio_id` |
| `avisacorte-cortes` | `corte_id` (S, ULID) | `servicio`, `barrios` (L), `inicio`, `fin`, `descripcion`, `fuente_url`, `estado` (`programado`, `cancelado`), `horario` (nombre del horario de Scheduler), `creado_por`, `mes` (`YYYY-MM` de `inicio`) | `por-mes`: `mes` + `inicio` |

Las fechas (`creado_en`, `inicio`, `fin`) se guardan como texto ISO 8601 en UTC con `Z` y precisión de segundos (`2026-12-06T15:30:00Z`). Con un formato fijo, el orden alfabético coincide con el cronológico, que es lo que necesita el índice `por-mes`.

## Variables de entorno

| Variable | Ejemplo | Uso |
| --- | --- | --- |
| `APP_ENV` | `local` o `prod` | Activa el administrador simulado y los endpoints locales. En la Lambda, `local` usa el correo por log; si falta, se asume `prod` |
| `AWS_REGION` | `us-east-1` | Región única |
| `TABLA_BARRIOS`, `TABLA_SUSCRIPCIONES`, `TABLA_CORTES` | `avisacorte-cortes` | Nombres de tablas |
| `COLA_AVISOS_URL` | URL de SQS | Cola de avisos |
| `SCHEDULER_GRUPO` | `avisacorte` | Grupo de horarios |
| `SCHEDULER_ROL_ARN` | ARN del rol que usa Scheduler para escribir en la cola | Destino de los recordatorios |
| `PARAM_CLAVE_TOKENS` | `/avisacorte/clave-tokens` | Nombre del parámetro `SecureString` de SSM, que la app y la Lambda leen una vez al arrancar. Con `APP_ENV=local` no se lee: se usa una clave fija de desarrollo, que no es secreta |
| `REMITENTE` | `avisos@cortes.tu-dominio.com` | Remitente de SES (solo Lambda) |
| `URL_PUBLICA` | `https://cortes.tu-dominio.com` | Enlaces en los correos |
| `HORAS_RECORDATORIO` | `12` | Anticipación del recordatorio; se baja para la demo |
| `DYNAMODB_ENDPOINT`, `SQS_ENDPOINT` | `http://localhost:8000` | Solo en local |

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
- La Lambda depende solo de la biblioteca estándar y de boto3. Lee su configuración de `os.environ`.
- `datos/barrios.csv` va en UTF-8 con encabezado `barrio_id,codigo_oficial,nombre,comuna,tipo`. `barrio_id` es un slug (`^[a-z0-9]+(-[a-z0-9]+)*$`), `codigo_oficial` tiene 4 dígitos, `nombre` y `comuna` no están vacíos y `tipo` es `barrio` o `sector`. Lo genera `scripts/datos/generar_barrios.py` (ver `datos/README.md`).
- El destino de los horarios de Scheduler es el ARN de la cola, derivado de `COLA_AVISOS_URL`.
