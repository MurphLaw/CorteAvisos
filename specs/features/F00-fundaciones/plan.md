# F00 · Plan técnico

Spec: `spec.md` (estado: Implementada) · Fecha: 2026-11-16

## Enfoque

Un solo proyecto `uv` en la raíz. Contiene dos paquetes de código: `app/` (FastAPI) y `lambda/notificador/` (Lambda). Como `lambda` es palabra reservada de Python, ese directorio no se importa como paquete: pytest agrega `lambda/` al `pythonpath` y el código se importa como `notificador.*`.

La app arma sus dependencias en `create_app()`, a partir de un `Settings` de `pydantic-settings`. Allí elige una sola vez el adaptador de horarios según `APP_ENV`.

La Lambda depende solo de la biblioteca estándar y de boto3, que ya trae el runtime de AWS, para no tener que empaquetar dependencias. Por eso lee su configuración de `os.environ` y no de `pydantic-settings`.

En local, `docker compose` levanta DynamoDB Local, ElasticMQ (con las colas ya definidas en su archivo de configuración), un servicio de una sola ejecución que crea las tablas y carga los barrios, la app y `notificador-local`. Este último monta `lambda/` como volumen y llama al mismo `handler`.

Se cumplen los invariantes 1 (región por defecto `us-east-1`), 3 (SES solo en la Lambda, con una prueba que lo vigila), 4 (tablas on-demand), 7 (horarios en `America/Bogota` hacia la cola) y 8 (fechas en UTC que se convierten al crear el horario).

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `pyproject.toml`, `.python-version`, `uv.lock` | Proyecto Python 3.12. Dependencias: `fastapi`, `uvicorn`, `boto3`, `pydantic`, `pydantic-settings`. Desarrollo: `pytest`, `ruff`, `httpx`, `moto[dynamodb,sqs,scheduler,ses]`. `[tool.ruff]` (py312, reglas E, F, I, UP, B) y `[tool.pytest.ini_options]` (`pythonpath = [".", "lambda"]`, `testpaths = ["tests"]`) | CA-00.1 |
| `app/config.py` | `Settings` con todas las variables de `02-arquitectura.md` (salvo `REMITENTE`, que es solo de la Lambda). `APP_ENV: Literal["local", "prod"]`. Valores por defecto locales. Un validador exige en `prod` las variables `COLA_AVISOS_URL`, `SCHEDULER_ROL_ARN`, `PARAM_CLAVE_TOKENS` y `URL_PUBLICA`, y nombra la que falta | CA-00.2, CA-00.3, CA-00.4 |
| `app/aws.py` | `cliente_dynamodb(settings)` y `cliente_sqs(settings)`: usan `endpoint_url` si está definido y si no la región `AWS_REGION` | CA-00.7 |
| `app/horarios.py` | `Protocol` `Horarios` con `crear_unico(nombre, cuando_utc, mensaje)`. `borrar(nombre)` se agrega en F02, que es quien cancela cortes. La conversión a hora de Colombia usa un desfase fijo UTC-5 (Colombia no tiene horario de verano), para no depender de `tzdata`. `HorariosLocal` escribe en el log. `HorariosScheduler` crea `at(...)` en `America/Bogota` dentro de `SCHEDULER_GRUPO`, con destino el ARN de la cola (derivado de `COLA_AVISOS_URL`) y rol `SCHEDULER_ROL_ARN` | CA-00.5, CA-00.6 |
| `app/main.py` | `create_app(settings=None)`: valida la configuración, configura el log de `app.*` en INFO hacia stdout (un solo handler), elige `Horarios` según `APP_ENV`, guarda las dependencias en `app.state` y registra las rutas. Crea FastAPI sin `/docs`, `/redoc` ni `/openapi.json` | CA-00.3, CA-00.4, CA-00.5, CA-00.16 |
| `app/rutas/salud.py` | `GET /health` → `{"estado": "ok"}`, sin dependencias | CA-04.3 |
| `scripts/local/inicializar.py` | Se ejecuta como `python -m scripts.local.inicializar`, para que encuentre el paquete `app`. Se niega a correr si `APP_ENV` no es `local`. Crea las tres tablas con sus claves, los índices `por-email` y `por-mes` y `PAY_PER_REQUEST`, sin fallar si ya existen. Valida todo el CSV (encabezado de cinco columnas, slug, duplicados, vacíos, `codigo_oficial` de 4 dígitos, `tipo`) antes de escribir; si hay un error, sale con código 1 y nombra la fila. Después escribe cada barrio con `put_item` del cliente. `put_item` sobrescribe por `barrio_id`, así que no duplica; para un catálogo de unos cientos de barrios en local, no hace falta escribir por lotes | CA-00.9, CA-00.10, CA-00.11 |
| `lambda/notificador/handler.py` | `handler(event, context)`: recorre `Records`, interpreta el JSON y despacha por `tipo` a un diccionario de manejadores (vacío en F00). Lo que no tiene manejador se registra y va a `batchItemFailures` | CA-00.13 |
| `lambda/notificador/correo.py` | `CorreoLocal` (log) y `CorreoSES` (`send_email` desde `REMITENTE`). `correo_desde_entorno()` elige según `APP_ENV` | CA-00.14 |
| `lambda/notificador/local.py` | `una_vuelta(sqs, cola_url)`: recibe hasta 10 mensajes, los convierte al formato de evento SQS→Lambda, llama a `handler` y borra solo los que no están en `batchItemFailures`. `preparar()` exige `APP_ENV=local`, deja `handler.CORREO = correo_desde_entorno()` y arma el cliente de la cola. `main()` repite la vuelta con long polling de 20 s | CA-00.15 |
| `tests/test_invariantes.py` | Guardias con AST: sin SES ni imports de `notificador` en `app/`, y solo biblioteca estándar, `boto3`/`botocore` y `notificador` en `lambda/notificador/` | CA-00.8, CA-00.17 |
| `Dockerfile` | Imagen de la app (`python:3.12-slim` + `uv sync --frozen --no-dev`, `uvicorn app.main:create_app --factory`). No incluye `lambda/` | CA-00.12 |
| `docker-compose.yml` | Servicios `dynamodb` (`amazon/dynamodb-local`, 8000), `elasticmq` (`softwaremill/elasticmq-native`, 9324), `inicializar` (una sola ejecución, después de `dynamodb`), `app` (8080, después de que `inicializar` termine) y `notificador-local` (misma imagen, con `./lambda` montado y comando `python -m notificador.local`). Todos con `APP_ENV=local` | CA-00.12 |
| `infra/local/elasticmq.conf` | Colas `avisacorte-avisos` y `avisacorte-avisos-dlq`, con redrive a la DLQ tras 3 recepciones (igual que CA-I03.5) | CA-00.12 |
| `README.md` | Sección "Desarrollo local" con el procedimiento manual de CA-00.12 | CA-00.12 |
| `specs/02-arquitectura.md` | Se actualiza la sección "Desarrollo local" (ver Contratos) | — |

## Contratos usados

- **Rutas**: `GET /health` sin cambios.
- **Tablas**: `avisacorte-barrios`, `avisacorte-suscripciones` (`por-email`) y `avisacorte-cortes` (`por-mes`), sin cambios.
- **Cola**: `avisacorte-avisos` y su DLQ `avisacorte-avisos-dlq`, sin cambios.
- **Variables de entorno**: todas las de la tabla, sin agregar ninguna. El ARN de la cola para Scheduler se deriva de `COLA_AVISOS_URL` (`https://sqs.<región>.amazonaws.com/<cuenta>/<nombre>` → `arn:aws:sqs:<región>:<cuenta>:<nombre>`), para no crear una variable nueva.
- **Cambios en `specs/02-arquitectura.md`** (en este mismo cambio): la sección "Desarrollo local" documenta los puertos, el servicio `inicializar`, el formato de `datos/barrios.csv`, `notificador-local` y la configuración de ElasticMQ. Además, reemplaza la frase "La Lambda … no se emula".

## Infraestructura necesaria

Ninguna en AWS. Todo corre en local o con moto. Se necesitan Docker y `uv` en la máquina de Sam (ya instalados: uv 0.11.24 y Docker 28.5.1).

## Pruebas

AWS se simula con moto: DynamoDB, SQS, Scheduler y SES. La app se prueba con `fastapi.testclient.TestClient`.

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-00.1 | `tests/test_proyecto.py::test_ca_00_1_pyproject_declara_python_312_ruff_y_pytest` (lee el archivo con `tomllib`) | — |
| CA-00.2 | `tests/test_config.py::test_ca_00_2_*` (4 pruebas: variables y tipos, endpoints opcionales, entero, `APP_ENV`) | `monkeypatch.setenv` |
| CA-00.3 | `tests/test_config.py::test_ca_00_3_prod_sin_variable_obligatoria_falla_nombrandola` y `tests/test_app.py::test_ca_00_3_create_app_en_prod_sin_cola_falla_al_arrancar` | `monkeypatch` |
| CA-00.4 | `tests/test_config.py::test_ca_00_4_local_sin_variables_usa_valores_por_defecto` y `tests/test_app.py::test_ca_00_4_create_app_local_con_valores_por_defecto` | — |
| CA-00.5 | `tests/test_app.py::test_ca_00_5_*` (adaptador según `APP_ENV`; log de `app.*` en INFO con un solo handler) y `tests/test_horarios.py::test_ca_00_5_horarios_local_escribe_en_el_log` | moto |
| CA-00.6 | `tests/test_horarios.py::test_ca_00_6_*` (horario en moto, ARN derivado, fecha sin zona) | moto `scheduler` y `sqs` |
| CA-00.7 | `tests/test_aws.py::test_ca_00_7_*` (con y sin endpoint) | — (inspecciona `client.meta.endpoint_url`) |
| CA-00.8 | `tests/test_invariantes.py::test_ca_00_8_*` (detector, sin cliente de SES en `app/`, `app/` no importa `notificador`) | — (AST) |
| CA-04.3 | `tests/test_salud.py::test_ca_04_3_health_responde_ok_sin_aws` (endpoints a `http://127.0.0.1:1`) | — |
| CA-00.16 | `tests/test_salud.py::test_ca_00_16_la_app_no_expone_documentacion` (3 rutas, local y prod) | — |
| CA-00.9 | `tests/test_inicializar.py::test_ca_00_9_*` (tablas e índices, repetible, solo en local) | moto `dynamodb` |
| CA-00.10 | `tests/test_inicializar.py::test_ca_00_10_*` (carga repetible de la muestra; el catálogo real es válido) | moto, `tests/datos/barrios_muestra.csv` |
| CA-00.11 | `tests/test_inicializar.py::test_ca_00_11_*` (repetido, vacío, no slug, `codigo_oficial`, `tipo`, encabezado; código de salida del script) | moto |
| CA-00.12 | Manual: procedimiento en `README.md`, resultado en `tasks.md` | Docker |
| CA-00.13 | `tests/notificador/test_handler.py::test_ca_00_13_*` (lote vacío, sin manejador, lote mixto, sin cuerpo en el log) | — |
| CA-00.14 | `tests/notificador/test_correo.py::test_ca_00_14_*` (SES desde `REMITENTE`, local sin AWS, enmascarado, selección por entorno) | moto `ses` |
| CA-00.15 | `tests/notificador/test_local.py::test_ca_00_15_*` (borra procesados y deja fallidos, formato del evento, handler real, cola vacía, solo local, correo local al arrancar) | moto `sqs` |
| CA-00.17 | `tests/test_invariantes.py::test_ca_00_17_*` (detector e imports de `lambda/notificador/`) | — (AST) |

Cada prueba se llama `test_ca_NN_n_…` y lleva el ID del criterio en su docstring, para que la trazabilidad se pueda revisar con grep.

## Riesgos

- **Cobertura de moto para Scheduler**: resuelto en F00-T05. moto guarda la zona, el destino y el rol, y exige que el grupo exista (en AWS lo crea I03).
- **URLs de ElasticMQ**: la URL de la cola depende de `node-address` en su configuración. Se fija `host = elasticmq` para que la usen los contenedores. Desde el anfitrión se usa `localhost:9324`.
- **Pruebas de moto en Windows**: se forzarán credenciales falsas (`AWS_ACCESS_KEY_ID=testing`) en `conftest.py`, para no tocar nunca la cuenta real.
- **Catálogo de barrios**: resuelto con S1-08. `datos/barrios.csv` existe (342 filas) y una prueba vigila su formato.
- **Pendientes para otras features**: los hallazgos del `/verificar` que no se corrigen en F00 están en "Faltantes" de `ROADMAP.md`. Son `ActionAfterCompletion` (F02), `nombre` y `comuna` no vacíos (F01), la imagen sin root y `--proxy-headers` (I03/I04), el empaquetado de la Lambda (I04) y la respuesta de `delete_message_batch`.
