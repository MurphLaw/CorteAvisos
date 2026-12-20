# AvisaCorte

Avisos por correo de los cortes programados de agua y energía en Cali, por barrio. Proyecto final del curso Programación en la nube, desplegado en AWS.

- Diseño completo: documento "Alertas de cortes de agua y luz en Cali — Diseño en AWS".
- Costos: hoja "Presupuesto AWS — AvisaCorte".
- Hoja de ruta y estado: [`ROADMAP.md`](ROADMAP.md).

## Cómo está organizado

Este repositorio sigue desarrollo guiado por especificaciones (SDD): primero se escribe qué debe hacer el sistema y cómo se verifica, y solo después el código.

| Ruta | Qué contiene |
| --- | --- |
| `CLAUDE.md` | Memoria del proyecto que Claude Code carga en cada sesión: norte, flujo de trabajo y reglas |
| `specs/00-constitucion.md` | Objetivo final, alcance, invariantes de arquitectura y definición de terminado |
| `specs/01-producto.md` | Usuarios, historias, glosario y criterios de éxito de la demo |
| `specs/02-arquitectura.md` | Componentes, flujos y contratos (rutas, mensajes, tablas, variables) |
| `specs/features/` | Specs de la app (F01–F04) y plantillas de spec, plan y tareas |
| `specs/infra/` | Specs de infraestructura (I01–I05) |
| `specs/decisiones/` | Registros de decisión (ADR) |
| `.claude/skills/` | Skills del flujo SDD para Claude Code |
| `.claude/agents/revisor-spec.md` | Subagente que revisa los cambios contra las specs |
| `.claude/settings.json` | Hook de inicio de sesión y permisos (Terraform y AWS CLI piden confirmación) |
| `scripts/claude/contexto-sesion.sh` | Inyecta el norte y lo pendiente de la hoja de ruta al iniciar cada sesión |
| `infra/iam/` | Usuario y políticas de Carlos |

## Primeros pasos

**Sam**

1. Sube este kit a un repositorio nuevo de GitHub, protege `main` y agrega a Carlos.
2. Sigue `infra/iam/README.md` para crear el usuario de Carlos.
3. Abre Claude Code en la raíz del repositorio y escribe `/hoja-de-ruta` para ver la semana 1.

**Carlos**

1. Entra a AWS con tu usuario y activa el MFA (`infra/iam/README.md`).
2. Clona el repositorio. Si usas Claude Code, la skill `infra-aws` te dará pasos de consola explicados para cada tarea.
3. Tus tareas tienen tu nombre en `ROADMAP.md`. Empieza por S1-03, S1-04 y S1-05.

## Flujo con Claude Code

| Comando | Cuándo |
| --- | --- |
| `/especificar F01-suscripcion` | Antes de construir algo nuevo o cambiar comportamiento |
| `/planificar F01-suscripcion` | Cuando la spec está aprobada |
| `/implementar F01-suscripcion` | Para la siguiente tarea de la feature |
| `/verificar F01-suscripcion` | Antes de abrir un pull request |
| `/hoja-de-ruta` | Al empezar o cerrar una sesión |

Al iniciar, reanudar o compactar una sesión, el hook recuerda el objetivo y muestra lo pendiente de la semana en foco. Así Claude no pierde de vista para qué se escribe cada línea.

## Desarrollo local

Necesitas `uv` y Docker Desktop. El detalle está en `specs/features/F00-fundaciones/`.

```bash
uv sync                  # instala Python 3.12 y las dependencias
uv run pytest            # pruebas (AWS simulado con moto)
uv run ruff check .      # lint
docker compose up --build
```

`docker compose up` levanta:

| Servicio | Puerto | Qué hace |
| --- | --- | --- |
| `dynamodb` | 8000 | DynamoDB Local, en memoria |
| `elasticmq` | 9324 | Colas `avisacorte-avisos` y `avisacorte-avisos-dlq` |
| `inicializar` | — | Crea las tablas y carga `datos/barrios.csv`; luego termina |
| `app` | 8080 | Servicio web: <http://localhost:8080/health> |
| `notificador-local` | — | Consume la cola y llama al `handler` de la Lambda; los correos salen en su log |

`inicializar` carga por defecto el catálogo real, `datos/barrios.csv`, con 342 barrios y sectores; su fuente está en [`datos/README.md`](datos/README.md). Para arrancar más rápido con solo 3 barrios, usa la muestra de las pruebas:

```bash
BARRIOS_CSV=tests/datos/barrios_muestra.csv docker compose up --build
```

En PowerShell: `$env:BARRIOS_CSV="tests/datos/barrios_muestra.csv"; docker compose up --build`.

En AWS, `inicializar` no corre: se niega fuera de `APP_ENV=local`. Allí el catálogo lo carga Carlos con `scripts/cargar_barrios.py` desde CloudShell (F05, paso 5 de `infra/consola/S2-04-tablas-y-clave.md`).

### Verificación manual (F00 · CA-00.12)

Con `docker compose up` corriendo, en otra terminal:

1. La app responde:
   `curl http://localhost:8080/health` → `{"estado":"ok"}`. En cambio, `/docs` responde 404 (CA-00.16).
2. Existen las tablas:
   `uv run python -c "import boto3; print(boto3.client('dynamodb', endpoint_url='http://localhost:8000', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local').list_tables()['TableNames'])"`
   → `avisacorte-barrios`, `avisacorte-cortes` y `avisacorte-suscripciones`.
3. Existen las colas:
   `uv run python -c "import boto3; print(boto3.client('sqs', endpoint_url='http://localhost:9324', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local').list_queues()['QueueUrls'])"`
   → `avisacorte-avisos` y `avisacorte-avisos-dlq`.
4. `notificador-local` consume la cola. Encola un mensaje de prueba:
   `uv run python -c "import boto3; boto3.client('sqs', endpoint_url='http://localhost:9324', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local').send_message(QueueUrl='http://localhost:9324/000000000000/avisacorte-avisos', MessageBody='{\"version\": 1, \"tipo\": \"aviso\", \"corte_id\": \"PRUEBA\"}')"`
   y revisa su log con `docker compose logs notificador-local`. Al arrancar debe decir `con correo CorreoLocal`, y después debe mostrar el mensaje recibido. Como el corte `PRUEBA` no existe, F03 lo registra como error, se reintenta y, tras 3 recepciones, termina en la DLQ (CA-03.7).

### Verificación manual (F01 · suscripción, confirmación y baja)

Con `docker compose up --build` corriendo (catálogo real) y en otra terminal. Usa un correo de dominio reservado, como `prueba@avisacorte.example`: en local no sale ningún correo.

1. Formulario: abre <http://localhost:8080/>. Debe mostrar 342 barrios agrupados en las comunas 1 a 22 y, en el pie, la fuente del catálogo.
2. Suscripción (CA-01.1): marca dos barrios, escribe el correo y pulsa "Suscribirme". Debe aparecer "Revisa tu correo". Sin navegador:
   `curl -X POST http://localhost:8080/api/suscripciones -H "Content-Type: application/json" -d '{"email":"prueba@avisacorte.example","barrios":["san-fernando-viejo","el-ingenio"]}'` → 202.
3. Suscripciones `pendiente`:
   `uv run python -c "import boto3; d=boto3.client('dynamodb', endpoint_url='http://localhost:8000', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local'); print([(i['barrio_id']['S'], i['estado']['S']) for i in d.scan(TableName='avisacorte-suscripciones')['Items']])"`.
4. Correo de confirmación: `docker compose logs notificador-local` lo muestra completo, con el enlace (F03).
5. Confirmación (CA-01.7): abre el enlace del correo del paso 4. También puedes firmarlo a mano con la clave local:
   `uv run python -c "from datetime import UTC, datetime; from app.clave import CLAVE_LOCAL; from app.tokens import firmar_confirmacion; print('http://localhost:8080/confirmar?token=' + firmar_confirmacion(CLAVE_LOCAL, 'prueba@avisacorte.example', ['san-fernando-viejo', 'el-ingenio'], datetime.now(UTC)))"`.
   Abre el enlace: "Suscripción confirmada" con los dos barrios, y en la tabla quedan `confirmada`.
6. Baja (CA-01.9):
   `uv run python -c "from app.clave import CLAVE_LOCAL; from app.tokens import firmar_baja; print('http://localhost:8080/baja?token=' + firmar_baja(CLAVE_LOCAL, 'prueba@avisacorte.example'))"`.
   Abre el enlace: "Te diste de baja", y la tabla queda vacía. Si lo abres otra vez, ves la misma página.
7. Logs (CA-01.15): `docker compose logs app` muestra el correo como `p***@avisacorte.example` y los enlaces como `token=***`.

### Verificación manual (F02 · panel de cortes)

Con `docker compose up --build` corriendo (catálogo real). Abre el panel en <http://localhost:8080/admin>, **no** en `127.0.0.1:8080`: los formularios de `/admin` comprueban que el `Origin` sea el de `URL_PUBLICA` (`http://localhost:8080` en local), y desde otra dirección responden 403 (CA-02.13). En local no hay login: entras como el administrador simulado `admin@avisacorte.local`.

1. Panel (CA-02.3): `/admin` muestra "No hay cortes registrados este mes ni el siguiente" y el formulario con los 342 barrios por comuna.
2. Registro (CA-02.4 y CA-02.5): elige "Agua", marca dos barrios, pon un inicio dentro de varios días y un fin posterior, una descripción y, si quieres, un enlace; pulsa "Registrar corte". Vuelves a `/admin` con el corte en la lista, en hora de Colombia y con "Editar" y "Cancelar". Sin navegador:
   `curl -i -H "Origin: http://localhost:8080" --data-urlencode servicio=agua --data-urlencode barrios=san-fernando-viejo --data-urlencode barrios=el-ingenio --data-urlencode inicio=2026-12-15T08:00 --data-urlencode fin=2026-12-15T18:00 --data-urlencode "descripcion=Mantenimiento de la red" http://localhost:8080/admin/cortes` → 303 a `/admin`.
3. Horario y aviso: `docker compose logs app` muestra `Horario local avisacorte-recordatorio-<corte_id> at(...)` 12 horas antes del inicio, y la línea `Corte <corte_id> registrado: ... por a***@avisacorte.local`. `docker compose logs notificador-local` muestra el fan-out del `aviso` y, si hay suscriptores confirmados en esos barrios, sus correos (F03). En local el recordatorio no llega a la cola: `HorariosLocal` solo lo escribe en el log.
4. Corte guardado en UTC: toma el `<corte_id>` de la línea `Corte <corte_id> registrado` del paso 3 y léelo por su clave (sin `Scan`, que solo se usa con el catálogo):
   `uv run python -c "import boto3; d=boto3.client('dynamodb', endpoint_url='http://localhost:8000', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local'); print(d.get_item(TableName='avisacorte-cortes', Key={'corte_id': {'S': '<corte_id>'}})['Item'])"`.
5. Errores (CA-02.6): envía el formulario con el fin antes del inicio y sin descripción. La página vuelve con 422, los errores junto a cada campo y lo que escribiste.
6. Edición (CA-02.8 y CA-02.9): pulsa "Editar". El formulario trae los datos en hora de Colombia. Cambia solo la descripción y guarda: no sale un `aviso` nuevo. Cambia el fin y guarda: sale un `aviso` nuevo, y el log muestra el horario borrado y creado otra vez.
7. Cancelación (CA-02.11): pulsa "Cancelar". El corte queda `cancelado` y sin enlaces, el log muestra el horario borrado y `notificador-local` recibe la `cancelacion`. Abrir `/admin/cortes/<corte_id>` o cancelarlo otra vez da 409 con el motivo; un `corte_id` que no existe da 404 (CA-02.10).

### Verificación manual (F03 · correos de punta a punta)

Con `docker compose up --build` corriendo (catálogo real) y, en otra terminal, `docker compose logs -f notificador-local`. En local los correos no salen: `notificador-local` los escribe completos en su log, con los enlaces, y el destinatario enmascarado (CA-03.16 vale para SES). Usa `prueba@avisacorte.example` y abre todo en `http://localhost:8080`.

1. Confirmación (CA-03.3): en <http://localhost:8080/> suscríbete a dos barrios, por ejemplo San Fernando Viejo y El Ingenio. El log muestra `Correo local para p***@avisacorte.example | Confirma tu suscripción a AvisaCorte`, el texto con los dos barrios y el enlace `http://localhost:8080/confirmar?token=…`, y la línea `Correo confirmacion enviado a p***@avisacorte.example`.
2. Abre ese enlace: "Suscripción confirmada" con los dos barrios.
3. Aviso (CA-03.4 y CA-03.9): en <http://localhost:8080/admin> registra un corte en uno de esos barrios. El log muestra `Fan-out de aviso del corte <corte_id>: 1 destinatarios` y después el correo `Corte de agua en … el <día>`, con los barrios, el horario en hora de Colombia, la descripción, la fuente si la pusiste y el enlace de baja.
4. Recordatorio: en local Scheduler solo escribe el horario en el log, así que el `recordatorio` se encola a mano con el `<corte_id>` del paso 3:
   `uv run python -c "import boto3; boto3.client('sqs', endpoint_url='http://localhost:9324', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local').send_message(QueueUrl='http://localhost:9324/000000000000/avisacorte-avisos', MessageBody='{"version": 1, "tipo": "recordatorio", "corte_id": "<corte_id>"}')"`
   El log muestra el correo `Recordatorio: corte de agua en …`.
5. Cancelación (CA-03.4): en `/admin` cancela el corte. El log muestra el correo `Cancelado: corte de agua en …`.
6. Aviso tardío (CA-03.5): encola otra vez un `aviso` del corte cancelado (como en el paso 4, con `"tipo": "aviso"`). El log dice `Sin correos de aviso del corte <corte_id>: el corte está cancelado` y no sale ningún correo.
7. Baja (CA-03.9): abre el enlace de baja de cualquiera de los correos: "Te diste de baja".
8. Mensaje inválido (CA-03.1): `uv run python -c "import boto3; boto3.client('sqs', endpoint_url='http://localhost:9324', region_name='us-east-1', aws_access_key_id='local', aws_secret_access_key='local').send_message(QueueUrl='http://localhost:9324/000000000000/avisacorte-avisos', MessageBody='{"version": 2, "tipo": "aviso"}')"`. El log muestra `inválido: version distinta de 1` tres veces y el mensaje queda en `avisacorte-avisos-dlq`.

### Verificación manual (F04 · consulta pública)

Con `docker compose up --build` corriendo (catálogo real). Registra los cortes en <http://localhost:8080/admin> (no en `127.0.0.1`, ver F02) y revisa la portada en otra pestaña. El panel no acepta un inicio en el pasado, así que el corte "en curso" se registra para dentro de unos minutos.

1. Sin cortes (CA-04.2): parte de DynamoDB Local vacío. Corre en memoria, así que basta con `docker compose down` y otra vez `docker compose up --build` si ya registraste cortes en esta sesión (por ejemplo, con la verificación de F02 o F03). <http://localhost:8080/> muestra el formulario de suscripción y, debajo, "Próximos cortes" con el selector de barrio y "No hay cortes programados.".
2. Registra en `/admin` tres cortes:
   - **A**: agua en San Fernando Viejo y El Ingenio, dentro de varios días, con un enlace de fuente.
   - **B**: energía en Granada, al día siguiente de A, sin fuente.
   - **C**: agua en El Ingenio, con inicio dentro de **2 minutos** y fin dentro de **6 minutos**.
3. Lista (CA-04.1 y CA-04.10): recarga `/`. Aparecen C, A y B, en ese orden (por inicio), con "agua" o "energía", los nombres de los barrios, "Del … al …" en hora de Colombia y la descripción. Solo A tiene "Ver anuncio original", que abre en otra pestaña.
4. En curso (CA-04.1): cuando pase el inicio de C, recarga: C dice "En curso". Cuando pase su fin, recarga: C ya no aparece.
5. Cancelado (CA-04.1): cancela B en `/admin` y recarga `/`: B ya no aparece.
6. Filtro (CA-04.5 y CA-04.8): en el selector, elige "El Ingenio" (Comuna 17) y pulsa "Ver cortes". La dirección pasa a `/cortes?barrio=el-ingenio`, el título dice "Próximos cortes en El Ingenio", aparece solo A y el selector conserva "El Ingenio". Funciona igual con JavaScript desactivado en el navegador.
7. Barrio sin cortes (CA-04.5): elige otro barrio, por ejemplo Granada después de cancelar B: "No hay cortes programados en Granada.". El enlace "Ver todos los cortes" vuelve a `/`.
8. Barrio desconocido y sin barrio (CA-04.6 y CA-04.7):
   `curl -i "http://localhost:8080/cortes?barrio=no-existe"` → 200 con "No encontramos ese barrio".
   `curl -i "http://localhost:8080/cortes?barrio="` → 303 con `location: /`.
   Si envías el selector con "Elige un barrio", vuelves a la portada.

