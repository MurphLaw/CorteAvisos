# F01 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-12-06

## Enfoque

Todo vive en `app/` y se arma en `create_app()`, igual que en F00. Ahí se crean una sola vez:

- los clientes de DynamoDB y SQS (`app/aws.py`);
- la clave de tokens: constante en local, SSM en `prod`;
- el catálogo de barrios, que se lee de la tabla la primera vez que se usa y queda en memoria.

Las rutas son funciones síncronas (`def`), así que FastAPI las corre en su pool de hilos y las llamadas bloqueantes de boto3 no frenan el bucle de eventos. Eso importa en la prueba de carga.

El módulo de tokens (`app/tokens.py`) usa solo `hmac`, `hashlib`, `base64` y `json`. La Lambda también firma tokens (F03), pero no puede importar `app/`, y la app no puede importar `notificador` (guardia de CA-00.8). Por eso F03 tendrá su propia copia, y una prueba de interoperabilidad comprobará que ambas copias producen y aceptan los mismos tokens. Son unas 40 líneas, y duplicarlas es más simple que crear un paquete compartido que cambie la imagen y el zip de la Lambda (X-07).

No hay puertos nuevos: repositorio y cola tienen una sola implementación con boto3. Se respetan los invariantes 3 (la app solo encola, no envía correos), 4 (DynamoDB) y 8 (`creado_en` en UTC).

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `scripts/local/inicializar.py` | `leer_barrios` rechaza filas con `nombre` o `comuna` vacíos, con el número de fila | CA-01.16 |
| `datos/README.md` | Anota que `nombre` y `comuna` son obligatorios | CA-01.16 |
| `app/tokens.py` | `firmar_confirmacion(clave, email, barrios, ahora)`, `firmar_baja(clave, email)` y `verificar(clave, token, proposito, ahora) -> Carga`. Formato `<carga>.<firma>` en base64url sin relleno, con carga JSON `{p, e, b, t}` (spec, "Reglas"). Compara con `hmac.compare_digest`. Cualquier fallo (formato, firma, propósito, vencido) lanza `TokenInvalido`. `VIGENCIA_CONFIRMACION = 48 h`. `ahora` se inyecta para probar el vencimiento | CA-01.10, CA-01.11 |
| `app/clave.py` | `CLAVE_LOCAL` (constante de desarrollo, marcada como no secreta) y `leer_clave(settings, ssm)`. En local devuelve la constante sin llamar a SSM. En `prod` hace `get_parameter(Name=…, WithDecryption=True)`, y si falla lanza un error que nombra el parámetro | CA-01.12 |
| `app/catalogo.py` | `Catalogo(dynamodb, tabla)`. La primera vez que se usa hace un `Scan` paginado protegido con un `threading.Lock`, y después responde desde memoria. Si la lectura falla o la tabla está vacía (catálogo aún sin cargar), no guarda nada y vuelve a leer en la siguiente consulta. `faltantes(ids) -> list` devuelve los que no están, en el orden recibido. `nombres(ids)` sirve para la página de confirmación. `por_comuna()` devuelve las comunas en orden numérico, con sus barrios ordenados por nombre sin distinguir tildes ni mayúsculas | CA-01.2, CA-01.13, CA-01.14 |
| `app/cola.py` | `encolar(sqs, cola_url, mensaje: dict)`: `send_message` con el JSON. F02 lo reutiliza | CA-01.1 |
| `app/suscripciones.py` | Clase `Suscripciones(dynamodb, tabla)` sobre el cliente de DynamoDB. `creado_en` en formato `2026-12-06T15:30:00Z`. `guardar_pendientes(email, barrios, ahora)` hace un `put_item` por barrio con `ConditionExpression="attribute_not_exists(email) OR estado = :pendiente"`, e ignora `ConditionalCheckFailedException` para no tocar las `confirmada`. `confirmar(email, barrios) -> list` hace un `update_item` por barrio con `attribute_exists(email)` y devuelve los que se confirmaron. `dar_de_baja(email)` consulta el índice `por-email` (paginado) y borra cada suscripción. `normalizar(email)` y `email_valido(email)` (patrón `local@dominio.tld`, máximo 254 caracteres, sin dependencia nueva) | CA-01.1, CA-01.3, CA-01.4, CA-01.5, CA-01.7, CA-01.8, CA-01.9 |
| `app/rutas/suscripciones.py` | `POST /api/suscripciones` con el modelo Pydantic `SolicitudSuscripcion {email: str, barrios: list[str]}`. Normaliza, quita repetidos conservando el orden, valida la cantidad (1 a 5) y el catálogo, guarda, encola `confirmacion` y responde 202. Si DynamoDB o SQS fallan (`ClientError`, `BotoCoreError`), responde 503 y registra el error con el correo enmascarado | CA-01.1 a CA-01.6 |
| `app/main.py` | Crea los clientes, la clave y el catálogo en `app.state`, y registra las rutas nuevas. Agrega un manejador de `RequestValidationError` que responde 422 `{"mensaje": …}` en español: un cuerpo que no es JSON da un mensaje genérico, y un campo que falta o tiene otro tipo se nombra. El manejador es global: si los formularios de `/admin` (F02) necesitan otra respuesta, F02 lo revisa. Monta `Jinja2Templates` sobre `app/plantillas/` | CA-01.2, CA-01.12 |
| `app/rutas/paginas.py` | `GET /` (formulario), `GET /confirmar` y `GET /baja`. `token` es opcional en la firma, para que si falta se muestre la página de enlace inválido (400) y no el 422 de FastAPI. Códigos: confirmación 200 o 404, baja 200, enlace inválido 400 | CA-01.7 a CA-01.10, CA-01.13 |
| `app/plantillas/` | `base.html` (con un pie que cita el catálogo Divipola de Planeación Municipal, como pide `datos/README.md`), `inicio.html` (correo, casillas de barrios agrupadas por comuna en `<details>` y un `<script>` corto con `fetch` a `POST /api/suscripciones` que muestra el `mensaje`), `confirmada.html`, `sin_suscripciones.html`, `baja.html` y `enlace_invalido.html`. F04 agregará los próximos cortes a `inicio.html` | CA-01.7 a CA-01.10, CA-01.13 |
| `app/rutas/errores.py` | `describir_error(error)`: operación y código del error de AWS para el log (`PutItem: ResourceNotFoundException`), sin el mensaje completo, que podría repetir datos | CA-01.6, CA-01.15, CA-01.17 |
| `app/logs.py` | `enmascarar(email)`, igual a la de la Lambda (no se puede importar); llega en F01-T06, porque el 503 la usa. `FiltroTokens`, un `logging.Filter` que reemplaza `token=<valor>` por `token=***` en los mensajes del log de acceso de uvicorn (`uvicorn.access`). `configurar_logs()` pasa aquí desde `main.py` e instala el filtro | CA-01.15 |
| `app/rutas/paginas.py` (`_no_disponible`) y `app/plantillas/servicio_no_disponible.html` | Cada página pública (`GET /`, `/confirmar`, `/baja`) captura `ClientError` y `BotoCoreError` y responde 503 con una página en español. El error queda en el log con la ruta sin query string y la operación que falló. No hay manejador global: las demás rutas (F02) deciden su respuesta | CA-01.17 |
| `pyproject.toml`, `uv.lock` | Dependencia `jinja2` (ya está en la constitución). En desarrollo, el extra `ssm` de moto | CA-01.12, CA-01.13 |
| `tests/test_app.py`, `tests/test_salud.py` | Las pruebas que arman la app en `prod` (CA-00.5 y CA-00.16) crean el parámetro en moto SSM, porque ahora `create_app()` lo lee al arrancar | CA-01.12 |
| `README.md` | Procedimiento manual de suscripción en local (F01-T10) | — |
| `specs/02-arquitectura.md` | Se actualiza en este mismo cambio (ver "Contratos usados") | — |

## Contratos usados

- **Rutas**: `GET /`, `POST /api/suscripciones`, `GET /confirmar` y `GET /baja`. Se documentan el cuerpo JSON y los códigos 202, 422, 503, 200, 400 y 404.
- **Mensaje**: `confirmacion` (`version`, `tipo`, `email`, `barrios`), sin cambios.
- **Tablas**: `avisacorte-barrios` (solo lectura), y `avisacorte-suscripciones` con su índice `por-email` (`estado`, `creado_en`), sin cambios.
- **Variables**: `PARAM_CLAVE_TOKENS` solo se lee en `prod`. En local se usa la clave fija. No hay variables nuevas.
- **Contrato nuevo, el token**: se documenta en `specs/02-arquitectura.md`, en la sección "Tokens de confirmación y baja", para que F03 firme con el mismo formato.
- **Formato de `barrios.csv`**: `nombre` y `comuna` pasan a ser obligatorios (CA-01.16).
- Todos estos cambios de `specs/02-arquitectura.md` se hacen junto con este plan.

## Infraestructura necesaria

Para implementar y probar F01 no hace falta AWS: todo corre con moto y `docker compose`. Para desplegar (hito H2) sí:

| Recurso | Spec | Responsable | Estado (ROADMAP) |
| --- | --- | --- | --- |
| Tablas `avisacorte-barrios` y `avisacorte-suscripciones` (`por-email`) | I03 · CA-I03.2 | Carlos | Pendiente (S2-04) |
| Parámetro `SecureString` `/avisacorte/clave-tokens` | I03 · CA-I03.3 | Carlos | Pendiente (S2-04) |
| Cola `avisacorte-avisos` y DLQ | I03 · CA-I03.5 | Carlos | Pendiente (S3-04) |
| Rol de la tarea web con `ssm:GetParameter` y `kms:Decrypt` sobre el parámetro, y escritura en la tabla y la cola | I03 · CA-I03.12 | Carlos | Pendiente (S4-01) |
| Catálogo cargado en la tabla real de `avisacorte-barrios` | I03 | Carlos y Sam | Sin tarea: el script de carga solo corre en local (ver Riesgos) |

## Pruebas

AWS se simula con moto (`dynamodb`, `sqs`, `ssm`). La app se prueba con `TestClient` y un fixture que crea las tablas y la cola en moto y carga `tests/datos/barrios_muestra.csv`. Cada prueba se llama `test_ca_01_n_…` y lleva el ID del criterio en su docstring. El repositorio y la cola tienen además sus propias pruebas en `tests/test_repositorio.py` (F01-T05), por criterio: CA-01.2 (formato del correo), CA-01.4, CA-01.5, CA-01.7, CA-01.8, CA-01.9 (también la paginación del índice) y CA-01.1 (mensaje y cola).

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-01.1 | `tests/test_suscripciones.py::test_ca_01_1_*`: suscripciones `pendiente` con `creado_en` en UTC, un solo mensaje `confirmacion` en la cola, 202 con su mensaje | moto `dynamodb`, `sqs` |
| CA-01.2 | `test_ca_01_2_el_motivo_no_repite_entradas_largas` (recorte a 40 caracteres) y `test_ca_01_2_*`, parametrizada: correo inválido, correo de 255 caracteres, lista vacía, 6 barrios, barrio fuera del catálogo, cuerpo que no es JSON, campo faltante. Cada caso da 422 con `mensaje`, la tabla queda vacía y la cola sin mensajes | moto |
| CA-01.3 | `test_ca_01_3_*`: con `[a, a, b]` se guardan 2 suscripciones; 6 ids con un repetido (5 distintos) da 202 | moto |
| CA-01.4 | `test_ca_01_4_*`: `" Ana@Ejemplo.COM "` → `ana@ejemplo.com` en la tabla y en el mensaje | moto |
| CA-01.5 | `test_ca_01_5_*`: una `confirmada` sigue igual y la respuesta y el mensaje son idénticos a los de un correo nuevo; una `pendiente` sigue `pendiente` y se vuelve a encolar | moto |
| CA-01.6 | `test_ca_01_6_*`: cola inexistente o tabla inexistente → 503 con su mensaje; error en el log con el correo enmascarado | moto (recurso ausente) |
| CA-01.7 | `tests/test_paginas.py::test_ca_01_7_*`: confirma solo los barrios del token, la página nombra esos barrios, abrirla dos veces da 200 | moto, `tokens` con `ahora` fijo |
| CA-01.8 | `test_ca_01_8_*`: sin suscripciones → 404 y la tabla sigue vacía; con algunas → confirma esas y no crea las otras | moto |
| CA-01.9 | `test_ca_01_9_*`: borra todos los barrios en cualquier estado, la segunda vez da 200, un correo sin suscripciones da 200, un token de baja "antiguo" sigue sirviendo | moto |
| CA-01.10 | `tests/test_tokens.py::test_ca_01_10_*` (alterado, vencido, propósito cruzado, otra clave, malformado, y `t` con decimales, booleano o fuera de rango) y `tests/test_paginas.py::test_ca_01_10_*` (400 en `/confirmar` y `/baja`, también sin `token`, y la tabla sin cambios) | — y moto |
| CA-01.11 | `tests/test_tokens.py::test_ca_01_11_*`: ida y vuelta de confirmación y de baja, base64url sin relleno, carga con `p`, `e`, `b`, `t` | — |
| CA-01.12 | `tests/test_clave.py::test_ca_01_12_*`: en local no se crea un cliente de SSM, en `prod` se lee con descifrado, en `prod` sin parámetro falla nombrándolo | moto `ssm` |
| CA-01.13 | La parte de JavaScript (enviar y mostrar el mensaje) se verifica a mano en un navegador (F01-T10). Como apoyo, `test_ca_01_13_la_portada_usa_las_horas_configuradas` (horas de `HORAS_RECORDATORIO`). `tests/test_paginas.py::test_ca_01_13_*`: 200 en HTML con todos los barrios de la muestra agrupados por comuna, un solo campo de texto (el correo) y el `fetch` a `/api/suscripciones` en la página | moto |
| CA-01.14 | `tests/test_catalogo.py::test_ca_01_14_*`: varias consultas y 20 hilos concurrentes hacen un solo `Scan` (espía sobre el cliente); paginación; `create_app()` no lee al arrancar; reintento tras un error o una tabla vacía. En T06 y T08 se agrega la misma comprobación a través de `GET /` y `POST /api/suscripciones` | moto y un cliente falso para la paginación |
| CA-01.15 | `tests/test_paginas.py::test_ca_01_15_las_paginas_no_envian_el_referer` (`no-referrer` en las cuatro páginas) y `tests/test_logs.py::test_ca_01_15_*`: `enmascarar`; `FiltroTokens` sobre un registro con la forma de `uvicorn.access`; y con `caplog`, los flujos de suscripción, error 503, confirmación y baja no dejan el correo completo ni el token en ningún log | moto |
| CA-01.17 | `tests/test_paginas.py::test_ca_01_17_*`: sin catálogo, `GET /` da 503 y el log nombra `Scan`; sin tabla de suscripciones, `/confirmar` y `/baja` dan 503 y el log nombra `UpdateItem` o `Query`, sin el correo ni el token; sin conexión (`EndpointConnectionError`) también da 503 en las tres; otra ruta que deja escapar un error de AWS no recibe la página 503 | moto (tabla borrada) y `monkeypatch` |
| CA-01.16 | `tests/test_inicializar.py::test_ca_01_16_*`: `nombre` vacío y `comuna` vacía fallan con el número de fila y sin cargar nada; el catálogo real (342 barrios) sigue siendo válido | moto |

## Riesgos

- **Dos copias del módulo de tokens.** Pueden separarse sin que nadie lo note. Para evitarlo, F03 agrega la copia en `lambda/notificador/tokens.py` y una prueba que firma con una copia y verifica con la otra. Queda anotado en "Faltantes" (X-09).
- **Consistencia del índice `por-email`.** Los índices secundarios globales son eventualmente consistentes. Si alguien se suscribe y se da de baja en el mismo segundo, `/baja` puede no ver la suscripción recién creada. Se acepta en el prototipo, porque abrir el enlace otra vez la borra.
- **`Scan` del catálogo.** Contradecía ADR-0002. Lo autoriza el ADR-0006, aceptado por Sam y pendiente de Carlos (X-11).
- **Catálogo en memoria.** Si se recarga la tabla con el servicio corriendo, cada tarea sigue con su copia hasta reiniciar. Se acepta: el catálogo casi nunca cambia, y un despliegue reinicia las tareas.
- **Carga del catálogo en AWS.** `scripts/local/inicializar.py` se niega a correr fuera de local, y ninguna tarea carga `barrios.csv` en la tabla real. Sin catálogo, el formulario sale vacío en la demo. Queda en "Faltantes" (X-10), para decidirlo con Carlos: ¿Terraform con `aws_dynamodb_table_item`, o un script de carga para `prod`?
- **Log de acceso.** El filtro cubre el log de uvicorn. Si en I05 se activan los logs de acceso del ALB, también guardarán la query string con el token.
- **Pruebas de `prod` existentes.** Ahora `create_app()` en `prod` llama a SSM, así que esas pruebas necesitan moto `ssm` (F01-T03).
