# I04 · Plan técnico

Spec: `I04-entrega-continua.md` (estado: Aprobada por Sam en workflows e imagen; CA-I04.4 y CA-I04.5 esperan a Carlos) · Fecha: 2026-12-14

## Enfoque

Hay dos workflows: `ci.yml` y `deploy.yml`.

- `ci.yml` corre en cada PR y también se puede llamar desde otro workflow (`workflow_call`). Tiene dos trabajos: `pruebas` (ruff y pytest con moto) e `imagen` (`docker build`).
- `deploy.yml` corre en cada push a `main` y con `workflow_dispatch`. Primero llama a `ci.yml`. Después vienen los trabajos `lambda` y `web`, en ese orden. Cada uno arranca solo si su variable del repositorio vale `si`.

Las credenciales salen del rol `avisacorte-despliegue`, que se asume por OIDC con `aws-actions/configure-aws-credentials`. El repositorio no guarda llaves.

Para tener pocas dependencias de terceros, solo hay tres acciones externas, todas fijadas por SHA: `actions/checkout`, `astral-sh/setup-uv` y `aws-actions/configure-aws-credentials`. El resto lo hace la AWS CLI que ya trae el runner, o un script propio:

- El login a ECR se hace con `aws ecr get-login-password | docker login`.
- El zip de la Lambda lo arma `scripts/empaquetar_lambda.py`, solo con la biblioteca estándar.
- La revisión de la task definition y la espera del servicio están en `scripts/desplegar_web.py`, con boto3.

Así la parte con lógica se prueba con pytest, y el YAML queda corto.

`desplegar_web.py` no se fía de `aws ecs wait services-stable`. Esa espera también termina bien cuando el circuit breaker ya volvió a la revisión anterior, porque el servicio queda estable con la versión vieja. Por eso el script hace su propia espera y solo termina bien si se cumplen dos cosas: el despliegue `PRIMARY` usa la revisión nueva y su `rolloutState` es `COMPLETED`. Si el estado es `FAILED`, si la revisión primaria es otra, o si pasan 15 minutos, termina con error.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios |
| --- | --- | --- |
| `Dockerfile` | Usuario de sistema `app` (uid 10001) y `USER app` después de `uv sync`. Al `CMD` de `uvicorn` se agregan `--proxy-headers` y `--forwarded-allow-ips "*"`. Los volúmenes de `docker compose` son de solo lectura, así que el usuario sin root no cambia nada en local. | CA-I04.12 |
| `scripts/empaquetar_lambda.py` | `empaquetar(origen, destino)` arma un zip con `notificador/*.py` en la raíz, sin `__pycache__`, con fechas fijas para que dos corridas den el mismo zip. Como CLI, escribe `dist/notificador.zip` y lista el contenido. | CA-I04.8 |
| `scripts/desplegar_web.py` | `nueva_definicion(actual, imagen)` es una función pura: copia la task definition vigente, cambia solo la imagen del contenedor `web` y quita los campos de solo lectura. `esperar_despliegue(ecs, …, reloj, dormir)` hace la espera descrita arriba. `main()` usa `--imagen` y nombres fijos (clúster `avisacorte`, servicio `web`, familia `avisacorte-web`). | CA-I04.9, CA-I04.10 |
| `.github/workflows/ci.yml` | Se dispara con `pull_request` hacia `main` y con `workflow_call`. Trabajo `pruebas`: `setup-uv` (versión 0.11.24, la del `Dockerfile`), `uv sync --frozen`, `uv run ruff check .` y `uv run pytest`. Trabajo `imagen`: `docker build .`. Pide solo `contents: read`. | CA-I04.1, CA-I04.2 |
| `.github/workflows/deploy.yml` | Se dispara con `push` a `main` y con `workflow_dispatch`. Permisos `id-token: write` y `contents: read`. `concurrency: despliegue-prod` sin cancelar el que está en curso. Región `us-east-1`. Trabajos: `pruebas` (usa `ci.yml`), `lambda` (si `vars.DESPLEGAR_LAMBDA == 'si'`) y `web` (si `vars.DESPLEGAR_WEB == 'si'` y `lambda` terminó bien u omitido). | CA-I04.6 a CA-I04.9 |
| `tests/test_entrega.py` | Pruebas del `Dockerfile` y de los workflows, leídos como texto: no se agrega PyYAML como dependencia directa. | CA-I04.6, CA-I04.7, CA-I04.11, CA-I04.12 |
| `tests/test_empaquetar_lambda.py`, `tests/test_desplegar_web.py` | Pruebas de los dos scripts. | CA-I04.8 a CA-I04.10 |
| `infra/iam/politicas/avisacorte-despliegue-confianza.json` y `-permisos.json` | Políticas del rol, con `__CUENTA__`, `__PROPIETARIO__` y `__REPOSITORIO__` como marcadores. | CA-I04.4, CA-I04.5 |
| `infra/consola/S4-02-rol-despliegue.md` | Guía para Carlos: proveedor OIDC en la consola y rol desde CloudShell (por la ruta `/avisacorte/`). | CA-I04.4, CA-I04.5 |
| `specs/02-arquitectura.md` | Sección nueva "Despliegue (I04)", escrita al planificar. | Contratos |

## Contratos usados

Se agregan en este cambio, en `specs/02-arquitectura.md`, sección "Despliegue (I04)":

- Imagen: `avisacorte-web:<sha completo>` en el repositorio de ECR `avisacorte-web`.
- Task definition: familia `avisacorte-web`, contenedor `web`. Servicio `web` en el clúster `avisacorte`.
- Roles de la tarea web: propongo `avisacorte-web-ejecucion` y `avisacorte-web-tarea` en `/avisacorte/`. I03 no los nombra; Carlos los confirma en S3-04 o S4-01, porque la política de despliegue los usa en `iam:PassRole`.
- Zip de la Lambda: `notificador/` en la raíz, handler `notificador.handler.handler`.
- Variables del repositorio: `AWS_ROL_DESPLIEGUE`, `DESPLEGAR_LAMBDA` y `DESPLEGAR_WEB`.

No cambian rutas, mensajes, tablas ni variables de entorno de la app.

## Infraestructura necesaria

| Recurso | Spec | Responsable | Estado | Bloquea |
| --- | --- | --- | --- | --- |
| Repositorio público en GitHub con `main` protegida | I04 (CA-I04.3), S1-06 | Sam | El repositorio existe; falta la protección | I04-T06 |
| Proveedor OIDC y rol `avisacorte-despliegue` | I04, S4-02 | Carlos | No existe | I04-T08 |
| Lambda `avisacorte-notificador` | I03, F03-T11 | Carlos | No existe | I04-T08 |
| Repositorio de ECR, clúster, servicio y task definition `avisacorte-web` | I03, S3-04 y S4-01 | Carlos | No existen | I04-T09 |

I04-T01 a I04-T05 no necesitan AWS: dejan el circuito conectado y en verde.

## Pruebas

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-I04.1, CA-I04.2 | `test_entrega.py`: `ci.yml` tiene los trabajos `pruebas` e `imagen`, corre en `pull_request` y `workflow_call`, usa `uv sync --frozen`, `ruff check` y `pytest`, y no tiene `id-token`. Además, un PR real (manual). | — |
| CA-I04.3 | Manual: Settings → Branches. | — |
| CA-I04.4, CA-I04.5 | Manual, en la guía: asumir el rol desde `main` funciona; desde otra rama falla. Revisión de las políticas contra el límite de permisos. | — |
| CA-I04.6, CA-I04.7 | `test_entrega.py`: disparadores, permisos, `concurrency`, condiciones `vars.DESPLEGAR_*`, `needs` y región. | — |
| CA-I04.8 | `test_empaquetar_lambda.py`: estructura del zip; `notificador.handler` se importa desde el zip en un subproceso; dos corridas dan bytes iguales. Además, manual: `CodeSha256` cambia. | Árbol temporal |
| CA-I04.9, CA-I04.10 | `test_desplegar_web.py`: `nueva_definicion` cambia solo la imagen y quita los campos de solo lectura; `esperar_despliegue` termina bien con `COMPLETED` y falla con `FAILED`, con otra revisión primaria o al pasar el plazo. Además, una prueba manual de rollback (I04-T10). | Cliente de ECS falso y reloj falso |
| CA-I04.11 | `test_entrega.py`: sin `aws-access-key-id`, `aws-secret-access-key` ni `secrets.AWS`; todo `uses:` externo lleva `@<40 hex>`. | — |
| CA-I04.12 | `test_entrega.py`: la última instrucción `USER` del `Dockerfile` no es `root` ni `0`, y el `CMD` trae las dos banderas. Además, `docker compose up` sigue sirviendo `/health` (manual). | — |

## Riesgos

- **El primer PR puede fallar en Linux** por una prueba que hoy solo corre en Windows (rutas, fin de línea). Se arregla en ese PR; no cambia la spec.
- **Los checks requeridos de la protección de `main` solo aparecen después de correr una vez.** Por eso I04-T06 va después del primer PR.
- **Los SHA de las acciones tienen que ser los de una versión publicada.** Se toman de la página de releases de cada acción al implementar, y el comentario al lado dice la versión.
- **`desplegar_web.py` no se prueba contra ECS real hasta la semana 4.** La lógica que decide éxito o fallo sí queda probada con un cliente falso.
- **`describe_task_definition` con `include=["TAGS"]` podría pedir además `ecs:ListTagsForResource`.** Si I04-T09 falla por eso, se agrega a la política (CA-I04.5) con la misma condición de recurso.
- **El ARN del rol en una variable del repositorio aparece en el log público** del paso `configure-aws-credentials`, porque GitHub muestra las entradas de cada paso; el número de cuenta va dentro del ARN. `mask-aws-account-id: true` lo oculta en los pasos siguientes, no en ese encabezado. Ver la pregunta en la bitácora del 2026-12-14.
- **Si Carlos usa otros nombres para los roles de la tarea web**, la política de despliegue se ajusta antes de crear el rol.
