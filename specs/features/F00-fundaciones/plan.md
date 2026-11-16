# F00 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-11-16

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
| `app/main.py` | `create_app(settings=None)`: valida la configuración, elige `Horarios` según `APP_ENV`, guarda las dependencias en `app.state` y registra las rutas | CA-00.3, CA-00.4, CA-00.5 |
| `app/rutas/salud.py` | `GET /health` → `{"estado": "ok"}`, sin dependencias | CA-04.3 |
| `scripts/local/inicializar.py` | Se ejecuta como `python -m scripts.local.inicializar`, para que encuentre el paquete `app`. Se niega a correr si `APP_ENV` no es `local`. Crea las tres tablas con sus claves, los índices `por-email` y `por-mes` y `PAY_PER_REQUEST`, sin fallar si ya existen. Valida todo el CSV (encabezado de cinco columnas, slug, duplicados, vacíos, `codigo_oficial` de 4 dígitos, `tipo`) antes de escribir; si hay un error, sale con código 1 y nombra la fila. Después escribe cada barrio con `put_item` del cliente. `put_item` sobrescribe por `barrio_id`, así que no duplica; para un catálogo de unos cientos de barrios en local, no hace falta escribir por lotes | CA-00.9, CA-00.10, CA-00.11 |
| `lambda/notificador/handler.py` | `handler(event, context)`: recorre `Records`, interpreta el JSON y despacha por `tipo` a un diccionario de manejadores (vacío en F00). Lo que no tiene manejador se registra y va a `batchItemFailures` | CA-00.13 |
| `lambda/notificador/correo.py` | `CorreoLocal` (log) y `CorreoSES` (`send_email` desde `REMITENTE`). `correo_desde_entorno()` elige según `APP_ENV` | CA-00.14 |
| `lambda/notificador/local.py` | `una_vuelta(sqs, cola_url)`: recibe hasta 10 mensajes, los convierte al formato de evento SQS→Lambda, llama a `handler` y borra solo los que no están en `batchItemFailures`. `main()` repite la vuelta con long polling de 20 s | CA-00.15 |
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
| CA-00.1 | `tests/test_proyecto.py::test_pyproject_declara_python_312_ruff_y_pytest` (lee el archivo con `tomllib`) | — |
| CA-00.2 | `tests/test_config.py::test_settings_expone_variables_de_arquitectura` y `test_app_env_rechaza_valor_desconocido` | `monkeypatch.setenv` |
| CA-00.3 | `tests/test_config.py::test_prod_sin_cola_falla_nombrando_variable` | `monkeypatch` |
| CA-00.4 | `tests/test_app.py::test_create_app_local_con_valores_por_defecto` | — |
| CA-00.5 | `tests/test_app.py::test_local_usa_horarios_local` y `test_prod_usa_horarios_scheduler` | moto |
| CA-00.6 | `tests/test_horarios.py::test_scheduler_crea_horario_unico_en_bogota_hacia_la_cola` | moto `scheduler` y `sqs` |
| CA-00.7 | `tests/test_aws.py::test_clientes_usan_endpoint_si_existe` y `test_clientes_usan_region_sin_endpoint` | — (inspecciona `client.meta.endpoint_url`) |
| CA-00.8 | `tests/test_invariantes.py::test_app_no_crea_cliente_ses` (recorre el AST de `app/`) | — |
| CA-04.3 | `tests/test_salud.py::test_health_responde_ok_sin_aws` (endpoints a `http://127.0.0.1:1`) | — |
| CA-00.9 | `tests/test_inicializar.py::test_crea_tablas_e_indices_on_demand` | moto `dynamodb` |
| CA-00.10 | `tests/test_inicializar.py::test_carga_barrios_y_es_repetible` | moto, `tests/datos/barrios_muestra.csv` |
| CA-00.11 | `tests/test_inicializar.py::test_csv_invalido_no_carga_nada` (parametrizada: repetido, vacío, no slug) | moto |
| CA-00.12 | Manual: procedimiento en `README.md` | Docker |
| CA-00.13 | `tests/notificador/test_handler.py::test_lote_vacio_y_tipo_sin_manejador` | — |
| CA-00.14 | `tests/notificador/test_correo.py::test_ses_envia_desde_remitente` y `test_local_no_llama_ses` | moto `ses` |
| CA-00.15 | `tests/notificador/test_local.py::test_una_vuelta_borra_procesados_y_deja_fallidos` | moto `sqs` |

Cada prueba lleva el ID del criterio en su docstring, para que la trazabilidad se pueda revisar con grep.

## Riesgos

- **Cobertura de moto para Scheduler**: resuelto en F00-T05. moto guarda la zona, el destino y el rol, y exige que el grupo exista (en AWS lo crea I03).
- **URLs de ElasticMQ**: la URL de la cola depende de `node-address` en su configuración. Se fija `host = elasticmq` para que la usen los contenedores. Desde el anfitrión se usa `localhost:9324`.
- **Pruebas de moto en Windows**: se forzarán credenciales falsas (`AWS_ACCESS_KEY_ID=testing`) en `conftest.py`, para no tocar nunca la cuenta real.
- **`datos/barrios.csv` todavía no existe** (S1-08). Las pruebas usan una muestra. La verificación manual CA-00.12 lo necesita.
