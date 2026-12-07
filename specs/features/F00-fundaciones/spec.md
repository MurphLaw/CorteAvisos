# F00 · Fundaciones del proyecto

Estado: Implementada (verificada 2026-11-16) · Responsable: Sam · Historias: ninguna (habilitadora) · Tarea: S1-09

## Para qué sirve

Deja el esqueleto sobre el que se construyen F01–F04: proyecto Python reproducible, app FastAPI configurable por entorno, entorno local con `docker compose` y la Lambda `notificador` lista para recibir lógica. No entrega valor al ciudadano por sí sola, pero sin ella no se puede avanzar en ninguno de los cinco puntos del objetivo final (constitución, sección 1). Además, adelanta `GET /health`, que el ALB necesita en la semana 4.

## Alcance

- Dentro:
  - `pyproject.toml` gestionado con `uv`, Python 3.12, configuración de `ruff` y `pytest`.
  - Paquete `app/` con la fábrica `create_app()` y la configuración tipada con `pydantic-settings`.
  - Puertos (interfaces) y adaptadores para horarios (Scheduler) y correo (SES), con versión local y versión de AWS elegidas por `APP_ENV`. Los repositorios de DynamoDB y la cola SQS se implementan una sola vez sobre boto3; en local cambia solo el endpoint (ver "Reglas").
  - `docker compose` con la app, DynamoDB Local, ElasticMQ y el contenedor `notificador-local`.
  - Script que crea las tablas e índices locales y carga `datos/barrios.csv`.
  - `GET /health` (cumple CA-04.3).
  - Esqueleto de `lambda/notificador/` con su `handler` y pruebas con moto.
- Fuera:
  - Lógica de negocio: suscripciones, cortes, fan-out y plantillas de correo (F01–F04).
  - Logs en JSON (S4-04) y enmascarado de correos en la app (CA-01.15, F01). La Lambda ya enmascara el destinatario en su correo local (CA-00.14), porque ese correo va al log.
  - Lectura de la clave de tokens desde SSM (llega con F01).
  - CI en GitHub Actions (S2-02) y empaquetado o despliegue de la imagen y la Lambda (I04).
  - Infraestructura real en AWS (I03).

## Criterios de aceptación

### Proyecto y calidad

- **CA-00.1** Dado un clon limpio del repositorio con `uv` instalado, cuando se ejecuta `uv sync` y luego `uv run pytest` y `uv run ruff check .`, entonces los tres terminan con código 0, y `pyproject.toml` declara `requires-python = ">=3.12,<3.13"` e incluye las secciones `[tool.ruff]` y `[tool.pytest.ini_options]`. Se verifica en la prueba `test_ca_00_1_pyproject_declara_python_312_ruff_y_pytest` (lee el archivo) y, de punta a punta, en el paso de CI de S2-02.

### Configuración

- **CA-00.2** Dadas las variables de entorno de `specs/02-arquitectura.md` que usa la app (todas salvo `REMITENTE`, que es solo de la Lambda), cuando se construye la configuración, entonces cada variable queda disponible con su nombre y tipo (`HORAS_RECORDATORIO` como entero, `DYNAMODB_ENDPOINT` y `SQS_ENDPOINT` opcionales) y `APP_ENV` solo acepta `local` o `prod`.
- **CA-00.3** Dado `APP_ENV=prod` y una variable obligatoria ausente (por ejemplo `COLA_AVISOS_URL`), cuando se llama a `create_app()`, entonces falla al arrancar con un error que nombra la variable que falta.
- **CA-00.4** Dado `APP_ENV=local` sin más variables, cuando se llama a `create_app()`, entonces arranca con los valores por defecto locales (nombres de tabla `avisacorte-*`, endpoints de DynamoDB Local y ElasticMQ, `HORAS_RECORDATORIO=12`).

### Fábrica y adaptadores

- **CA-00.5** Dado `APP_ENV=local`, cuando `create_app()` arma las dependencias, entonces el adaptador de horarios es el local, que escribe en el log en vez de llamar a Scheduler, y ese log se ve en la consola de la app (nivel INFO). Dado `APP_ENV=prod`, el adaptador es el de EventBridge Scheduler.
- **CA-00.6** Dado el adaptador de horarios de AWS y Scheduler simulado con moto, cuando se crea un horario único de prueba, entonces el horario existe en el grupo `SCHEDULER_GRUPO`, con zona `America/Bogota`, destino la cola de `COLA_AVISOS_URL` (su ARN, derivado de la URL) y rol `SCHEDULER_ROL_ARN` (invariante 7).
- **CA-00.7** Dado el entorno, cuando se construyen el cliente de DynamoDB y el de SQS, entonces usan `DYNAMODB_ENDPOINT` y `SQS_ENDPOINT` si están definidos y el endpoint de AWS en `AWS_REGION` si no.
- **CA-00.8** Ningún módulo de `app/` importa ni usa el cliente de SES. Se verifica con una prueba que recorre `app/` buscando `"ses"` en las llamadas a `boto3.client` (invariante 3).

### Rutas

- **CA-04.3** (de F04, implementado aquí) `GET /health` responde 200 con `{"estado": "ok"}` sin consultar DynamoDB ni SQS. Se verifica con endpoints apuntando a un puerto cerrado: la respuesta sigue siendo 200.
- **CA-00.16** La app solo expone las rutas de `specs/02-arquitectura.md`: `GET /docs`, `GET /redoc` y `GET /openapi.json` responden 404 en cualquier entorno.

### Entorno local

- **CA-00.9** Dado DynamoDB Local vacío (o moto en la prueba), cuando se ejecuta el script de inicialización, entonces existen las tablas `avisacorte-barrios`, `avisacorte-suscripciones` (con el índice `por-email`) y `avisacorte-cortes` (con el índice `por-mes`), con las claves y modos de facturación on-demand de `specs/02-arquitectura.md`.
- **CA-00.10** Dado un `barrios.csv` con columnas `barrio_id,codigo_oficial,nombre,comuna,tipo`, cuando se ejecuta el script, entonces cada fila queda como un ítem en `avisacorte-barrios` con esos cinco atributos. Si se ejecuta dos veces, no falla ni duplica. El `datos/barrios.csv` del repositorio cumple estas reglas (lo vigila una prueba).
- **CA-00.11** Dado un CSV con un encabezado distinto, o con un `barrio_id` repetido, vacío o que no es slug (`^[a-z0-9]+(-[a-z0-9]+)*$`), un `codigo_oficial` que no tiene 4 dígitos o un `tipo` que no es `barrio` ni `sector`, cuando se ejecuta el script, entonces termina con error, indica la fila y no carga ningún barrio.
- **CA-00.12** Dado `docker compose up`, cuando los contenedores están listos, entonces `GET http://localhost:8080/health` responde 200, existe la cola `avisacorte-avisos` (con su DLQ) en ElasticMQ, existen las tablas en DynamoDB Local y el contenedor `notificador-local` está consumiendo la cola. Un mensaje de prueba encolado a mano aparece en el log de `notificador-local`. **Verificación manual** (requiere Docker): se documenta el procedimiento en el README y se ejecuta antes de marcar S1-09.

### Lambda `notificador`

- **CA-00.13** Dado un evento de SQS con un lote vacío o con mensajes, cuando se invoca `lambda/notificador/handler.py::handler`, entonces responde con el formato de respuesta parcial `{"batchItemFailures": [...]}`. En el esqueleto, todo mensaje cuyo `tipo` aún no tiene manejador se registra y se reporta como fallido (luego F03, en CA-03.6, define el descarte definitivo).
- **CA-00.14** Dado el adaptador de correo de AWS de la Lambda y SES simulado con moto (con la identidad verificada), cuando se envía un correo de prueba, entonces SES lo registra con remitente `REMITENTE`. Dado el adaptador local, el correo se escribe en el log y no se llama a SES.
- **CA-00.15** Dado `notificador-local` apuntando a una cola con mensajes (SQS simulado con moto en la prueba), cuando ejecuta una vuelta de lectura, entonces arma un evento con el formato de SQS para Lambda, llama al mismo `handler` de la Lambda con el adaptador de correo local, borra de la cola los mensajes procesados y deja en la cola los que aparecen en `batchItemFailures`, para que se reintenten igual que en AWS. Al arrancar, `notificador-local` elige el adaptador de correo con `correo_desde_entorno()` y lo deja disponible para los manejadores. En AWS, F03 hace esa misma elección al cargar la Lambda.
- **CA-00.17** Los módulos de `lambda/notificador/` solo importan la biblioteca estándar, `boto3`/`botocore` y el propio paquete `notificador`, porque la Lambda se despliega sin dependencias empaquetadas. Se verifica con una prueba que recorre sus imports.

## Reglas y validaciones

- Nombres de tablas, cola, índices y variables tal cual `specs/02-arquitectura.md`.
- Puertos solo donde hay dos implementaciones reales:
  - **Horarios**: `local` (log) y `aws` (Scheduler).
  - **Correo**: `local` (log) y `aws` (SES). Vive solo en `lambda/notificador/` (invariante 3).
  - **Repositorios y cola**: una sola implementación con boto3. DynamoDB Local y ElasticMQ hablan el mismo protocolo, así que en local solo cambia el endpoint. Crear una interfaz con una única implementación iría contra el principio 3 de la constitución ("nada de abstracciones por si acaso").
- Los adaptadores se eligen una vez en `create_app()` (o al cargar la Lambda), nunca con `if APP_ENV` disperso por el código.
- `GET /health` no recibe dependencias de AWS.
- Puertos locales propuestos: app `8080`, DynamoDB Local `8000`, ElasticMQ `9324`.
- `notificador-local` solo existe en `docker compose`. Reutiliza el código de `lambda/notificador/` sin copiarlo: es un bucle de polling delgado alrededor de `handler`. No se despliega en AWS.
- `datos/barrios.csv` va en UTF-8, con encabezado; `nombre` conserva tildes, `barrio_id` no. Lo genera `scripts/datos/generar_barrios.py` desde la fuente oficial (ver `datos/README.md`).
- La configuración local no contiene secretos ni IDs de cuenta.

## Dependencias

- Infraestructura: ninguna en AWS. Solo Docker y `uv` en la máquina de desarrollo.
- Otras tareas: S1-08 entregó `datos/barrios.csv` (342 barrios y sectores). Las pruebas del script usan además un CSV de muestra en `tests/datos/`.
- Nueva dependencia: `pydantic-settings` (paquete aparte de Pydantic v2). No cambia ningún invariante.
- Al planificar hay que actualizar `specs/02-arquitectura.md`: puertos locales, formato de `barrios.csv`, configuración de ElasticMQ, adaptadores locales y el contenedor `notificador-local`. Este último reemplaza la frase "La Lambda se prueba con pytest y moto, no se emula": la Lambda sigue probándose con moto, pero en local la ejecuta `notificador-local`.

## Decisiones (2026-11-16, Sam)

1. Puertos y adaptadores solo para horarios y correo. Los repositorios y la cola tienen una única implementación con boto3.
2. En local, la cola la consume el contenedor `notificador-local` con el adaptador de correo local (CA-00.15). Así se mantiene cierto lo que dice `CLAUDE.md`: "los correos se imprimen en consola".
3. Se mantiene el ID `F00` para esta spec habilitadora.
4. (2026-11-16, Sam, durante F00-T12) El catálogo real trae `codigo_oficial` (Divipola) y `tipo` (`barrio` o `sector`). Se amplía el contrato: el CSV y la tabla `avisacorte-barrios` llevan los cinco campos. Cambian CA-00.10, CA-00.11 y `specs/02-arquitectura.md`.
5. (2026-11-16, Sam, tras el primer `/verificar`) Se corrigen los hallazgos de `revisor-spec` (tareas F00-T13 a F00-T17):
   - CA-00.15 incluye conectar el correo local al arrancar `notificador-local`.
   - CA-00.5 exige que el log local se vea.
   - Se agregan CA-00.16 (sin `/docs`, `/redoc` ni `/openapi.json`) y CA-00.17 (la Lambda solo usa la biblioteca estándar y boto3).
   - CA-00.2 excluye `REMITENTE` de la app de forma explícita.
   - El enmascarado de correos ya existe en el correo local de la Lambda.

## Preguntas abiertas

Ninguna.
