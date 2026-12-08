# F02 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-12-07

## Enfoque

Igual que F01, todo vive en `app/` y se arma en `create_app()`:

- un repositorio nuevo, `Cortes`, sobre el mismo cliente de DynamoDB;
- el puerto de horarios que dejó F00, al que se agrega `borrar(nombre)`;
- la cola de F01 (`encolar`).

No hay puertos nuevos ni variables de entorno nuevas.

Las rutas de `/admin` van en un `APIRouter` propio con dos dependencias que corren antes de cada ruta:

- `administrador`: lee el correo del encabezado `x-amzn-oidc-data` en `prod` o usa el administrador simulado en local. Si no puede, responde 401.
- `mismo_origen`: en los `POST`, compara `Origin` con el origen de `URL_PUBLICA`. Si no coinciden, responde 403.

Las rutas son síncronas (`def`), como en F01, para que boto3 corra en el pool de hilos.

Los formularios declaran todos sus campos como texto opcional (`Form("")`). Así FastAPI nunca lanza su 422 en JSON, y la validación es una función pura, `validar_corte(campos, catalogo, ahora)`. Esa función devuelve los datos limpios o un diccionario de errores por campo, y la ruta vuelve a mostrar el formulario con esos errores (CA-02.6).

Cada ruta ejecuta los pasos en el orden de CA-02.12: guardar, horario, cola. Los errores de AWS (`ClientError` y `BotoCoreError`) se atrapan en el `route_class` del router de `/admin` y dan 503 en HTML; no hay manejador global.

El nombre del horario es fijo por corte (`avisacorte-recordatorio-<corte_id>`), así que se guarda en el corte en la misma escritura. Si Scheduler falla después, el atributo apunta a un horario que no existe, y borrarlo luego no es un error.

Las escrituras de edición y cancelación son condicionales (`estado = programado`). Si otro administrador canceló el corte en el mismo momento, la condición falla y la respuesta es 409, sin pisar el cambio.

Se respetan:

- el invariante 3: F02 guarda, encola y programa, pero no envía correos;
- el invariante 6: la app no tiene login propio, solo lee el encabezado del ALB;
- el invariante 7: horarios `at()` en `America/Bogota` hacia la cola;
- el invariante 8: fechas en UTC;
- CA-04.4: la lista usa el índice `por-mes`, nunca un `Scan`.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `app/fechas.py` (nuevo) | `HORA_COLOMBIA` (UTC−5 fijo, pasa aquí desde `app/horarios.py`) y `a_texto_utc` (pasa aquí desde `app/suscripciones.py`; ambos módulos la importan de aquí). Funciones nuevas: `desde_hora_colombia(texto) -> datetime` (acepta `2026-12-10T08:00` y `2026-12-10T08:00:00`, sin zona; lanza `ValueError` si el formato no sirve); `mes_de(texto_utc) -> "YYYY-MM"` (del inicio en UTC); `para_formulario(texto_utc) -> "2026-12-10T08:00"`; y `para_mostrar(texto_utc) -> "10 de diciembre de 2026, 8:00 a. m."`, con meses en español escritos en el código, sin `locale`. F04 reutiliza `para_mostrar` | CA-02.3, CA-02.7, CA-02.8 |
| `app/ulid.py` (nuevo) | `nuevo_ulid(ahora) -> str`: 26 caracteres en base32 de Crockford, con 48 bits del tiempo en milisegundos y 80 bits de `secrets`. Unas 15 líneas con la biblioteca estándar; no se agrega una dependencia | CA-02.4 |
| `app/cortes.py` (nuevo) | Dataclass `Corte` con `corte_id`, `servicio`, `barrios`, `inicio`, `fin`, `descripcion`, `fuente_url`, `estado`, `horario`, `creado_por` y `mes`; `fuente_url` y `horario` son opcionales y no se escriben si faltan. Constantes `PROGRAMADO`, `CANCELADO`, `SERVICIOS = ("agua", "energia")`. `nombre_horario(corte_id)`. Clase `Cortes(dynamodb, tabla)`: `crear(corte)` (`put_item` con `attribute_not_exists(corte_id)`); `obtener(corte_id) -> Corte | None`; `reemplazar(corte)` (`put_item` con `estado = :programado`; si la condición falla lanza `CorteNoModificable`); `cancelar(corte_id)` (`update_item` de `estado` con la misma condición); `de_los_meses(meses) -> list[Corte]` (un `Query` paginado del índice `por-mes` por mes, unidos y ordenados por `inicio`). Funciones `editable(corte, ahora)` y `cancelable(corte, ahora)` de CA-02.10, que devuelven el motivo cuando no se puede (`cancelado`, `ya empezó`, `ya terminó`) | CA-02.3, CA-02.4, CA-02.9, CA-02.10, CA-02.11 |
| `app/formulario_corte.py` (nuevo) | `validar_corte(campos, catalogo, ahora) -> (DatosCorte | None, errores: dict[campo, mensaje])`, con todos los casos de CA-02.6. Quita los barrios repetidos conservando el orden y convierte `inicio` y `fin` con `desde_hora_colombia`. Límites: `descripcion` y `fuente_url` de hasta 500 caracteres, con `\r\n` cambiado por `\n` en la descripción antes de medir y guardar (el navegador cuenta uno para `maxlength`). Una fecha fuera de rango en UTC es inválida | CA-02.4, CA-02.6, CA-02.7 |
| `app/horarios.py` | `Horarios.borrar(nombre)`. `HorariosLocal.borrar` escribe en el log. `HorariosScheduler.borrar` hace `delete_schedule` en `SCHEDULER_GRUPO` e ignora `ResourceNotFoundException`. `crear_unico` agrega `ActionAfterCompletion="DELETE"`. `cuando_recordar(inicio_utc, horas, ahora) -> datetime | None` devuelve `inicio − horas` si está al menos 1 minuto en el futuro, o `None`; la ruta lo usa para decidir `horario` antes de guardar. `programar_recordatorio(horarios, corte_id, cuando_utc)` crea el horario `nombre_horario(corte_id)` con el mensaje `recordatorio` | CA-02.5, CA-02.9, CA-02.11 |
| `app/cola.py` | `mensaje_corte(tipo, corte_id)` para `aviso`, `recordatorio` y `cancelacion` | CA-02.4, CA-02.5, CA-02.9, CA-02.11 |
| `app/acceso.py` (nuevo) | `ADMIN_LOCAL = "admin@avisacorte.local"`. `correo_del_encabezado(valor) -> str | None`: separa el JWT en tres partes, decodifica la carga en base64url (con el relleno que falte) y lee `email`. Cualquier fallo devuelve `None`, sin verificar la firma (decisión 5). Dependencia `administrador(request) -> str`: en local devuelve `ADMIN_LOCAL`; en `prod`, sin encabezado o con uno ilegible, lanza `NoAutorizado`. Dependencia `mismo_origen(request)`: en métodos distintos de GET, si hay `Origin` y no es igual al origen (esquema, host y puerto) de `URL_PUBLICA`, lanza `OrigenNoPermitido`; `Origin: null` cuenta como distinto | CA-02.1, CA-02.2, CA-02.13 |
| `app/rutas/admin.py` (nuevo) | `APIRouter(prefix="/admin", dependencies=[Depends(administrador), Depends(mismo_origen)], route_class=RutaAdmin)`: las dos dependencias corren en todas las rutas, y las que escriben reciben el correo con el alias `Admin` (FastAPI no llama dos veces a `administrador`). Manejadores de `NoAutorizado` (401) y `OrigenNoPermitido` (403) registrados en `create_app()`, con una página HTML. Las rutas: `GET /admin` (lista de `mes_actual` y `mes_siguiente` en UTC y formulario vacío); `POST /admin/cortes` (validar; con errores, 422 con `admin_corte.html` y los valores escritos; si no, `cuando_recordar`, `crear`, `programar_recordatorio`, `encolar(aviso)` y 303); `GET /admin/cortes/{corte_id}` (404, 409 o formulario lleno); `POST /admin/cortes/{corte_id}` (404 o 409, validar, `reemplazar`, `borrar` y `programar_recordatorio`, `encolar(aviso)` solo si cambiaron `barrios`, `inicio` o `fin`, y 303); `POST /admin/cortes/{corte_id}/cancelar` (404 o 409, `cancelar`, `borrar`, `encolar(cancelacion)` y 303). `CorteNoModificable` da 409. `ClientError` y `BotoCoreError` dan 503 con `admin_mensaje.html` (referrer `same-origin` y enlace al panel) y una línea de log con `describir_error`. Se atrapan en `RutaAdmin`, el `route_class` del router de `/admin`: vale para todas sus rutas y no para el resto de la app (la página 503 pública de F01 habla de enlaces de correo y no sirve aquí). Después de cada registro, edición o cancelación queda una línea de log con `corte_id`, servicio, número de barrios y el correo enmascarado del administrador que hace la operación (en el registro coincide con `creado_por`). El reloj sale de `request.app.state.reloj`, para que las pruebas fijen la hora | CA-02.1 a CA-02.14 |
| `app/plantillas/` | `_barrios.html` (nuevo): la lista de casillas por comuna, sacada de `inicio.html` para que F01 y F02 usen la misma; F01 la incluye sin cambiar el HTML que produce. `_formulario_corte.html` (nuevo): los campos del formulario de corte, que comparten `admin.html` y `admin_corte.html`. `admin.html` (lista y formulario nuevo), `admin_corte.html` (formulario de corte nuevo con errores, o de edición, con errores junto a cada campo y los valores escritos; casillas marcadas; `datetime-local`), `admin_mensaje.html` (401, 403, 404, 409 y 503 con título y explicación). `base.html` pasa la política de referrer a un bloque: las páginas públicas siguen con `no-referrer` y las de `/admin` usan `same-origin` (ver Riesgos) | CA-02.3, CA-02.6, CA-02.8, CA-02.10, CA-02.13 |
| `app/main.py` | `app.state.cortes`, `app.state.reloj = lambda: datetime.now(UTC)`, el router de `/admin` y los manejadores de `NoAutorizado` y `OrigenNoPermitido` | CA-02.1, CA-02.13 |
| `pyproject.toml`, `uv.lock` | Dependencia `python-multipart`, que FastAPI necesita para leer formularios | CA-02.4 |
| `tests/test_horarios.py` | CA-00.6 comprueba también `ActionAfterCompletion = DELETE` | CA-02.5 |
| `README.md` | Procedimiento manual de `/admin` en local (F02-T10) | — |
| `specs/02-arquitectura.md` | Se actualiza junto con este plan (ver "Contratos usados") | — |

## Contratos usados

- **Rutas**:
  - `GET /admin`, `POST /admin/cortes`, `POST /admin/cortes/{corte_id}` y `POST /admin/cortes/{corte_id}/cancelar` ya estaban.
  - Ruta nueva: `GET /admin/cortes/{corte_id}`.
  - Se documentan los campos del formulario y los códigos 200, 303, 401, 403, 404, 409, 422 y 503, la comprobación de `Origin` y la lectura del correo de `x-amzn-oidc-data` sin verificar la firma.
- **Mensajes**: `aviso`, `recordatorio` y `cancelacion`, sin cambios. Se documenta que `aviso` también sale al editar barrios o fechas.
- **Tabla** `avisacorte-cortes` (índice `por-mes`), sin atributos nuevos:
  - `fuente_url` y `horario` pueden faltar;
  - `mes` se calcula del `inicio` en UTC;
  - la edición y la cancelación son escrituras condicionales.
- **Horarios**: nombre `avisacorte-recordatorio-<corte_id>`, `ActionAfterCompletion = DELETE` y borrado al editar o cancelar. Se documenta en el flujo de publicación.
- **Variables**: ninguna nueva. Se usan `SCHEDULER_GRUPO`, `SCHEDULER_ROL_ARN`, `HORAS_RECORDATORIO`, `COLA_AVISOS_URL`, `TABLA_CORTES` y `URL_PUBLICA` (para `Origin`).
- Todos estos cambios de `specs/02-arquitectura.md` se hacen junto con este plan.

## Infraestructura necesaria

Para implementar y probar F02 no hace falta AWS: todo corre con moto y `docker compose`. Para desplegar (hito H2) sí:

| Recurso | Spec | Responsable | Estado (ROADMAP) |
| --- | --- | --- | --- |
| Tabla `avisacorte-cortes` con índice `por-mes` (proyección completa) | I03 · CA-I03.2 | Carlos | Pendiente (S2-04) |
| Cola `avisacorte-avisos` y DLQ | I03 · CA-I03.5 | Carlos | Pendiente (S3-04) |
| Grupo de horarios `avisacorte` y rol `avisacorte-scheduler` (solo `sqs:SendMessage` en la cola) | I03 · CA-I03.7 | Carlos | Pendiente (S3-04) |
| Pool de Cognito `avisacorte-admins` con el cliente del ALB, que permita el alcance `email` | I03 · CA-I03.8 | Carlos | Pendiente (S3-04) |
| Regla `/admin*` del ALB con `authenticate-cognito` y alcance `openid email` | I03 · CA-I03.10 | Carlos | Pendiente (S4-01) |
| Rol de la tarea web: `dynamodb:PutItem`, `GetItem`, `UpdateItem` y `Query` en `avisacorte-cortes` y su índice; `scheduler:CreateSchedule` y `scheduler:DeleteSchedule` sobre `schedule/avisacorte/*`; `iam:PassRole` solo sobre `avisacorte-scheduler`; `sqs:SendMessage` en la cola | I03 · CA-I03.12 | Carlos | Pendiente (S4-01) |

## Pruebas

AWS se simula con moto (`dynamodb`, `sqs`, `scheduler`). En moto, Scheduler guarda `ActionAfterCompletion` y responde `ResourceNotFoundException` al borrar un horario que no existe (comprobado el 2026-12-07 con moto 5.2.5).

La app se prueba con `TestClient`, con un fixture que crea las tablas, la cola y el grupo de horarios, y carga `tests/datos/barrios_muestra.csv`. Las pruebas que dependen de la hora fijan `app.state.reloj`. Las de local usan `HorariosLocal`, y las de Scheduler arman la app en `prod` con moto. Cada prueba se llama `test_ca_02_n_…` y lleva el ID del criterio en su docstring.

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-02.1 | `tests/test_admin_acceso.py::test_ca_02_1_*`, parametrizada sobre las cinco rutas: en `prod`, sin encabezado o con uno ilegible (sin tres partes, carga que no es base64 o JSON, sin `email`) da 401 sin leer la lista; en local, 200 sin encabezado. `tests/test_admin.py`: en `prod`, los tres `POST` con un formulario válido y sin encabezado no cambian la tabla, la cola ni los horarios de Scheduler | moto |
| CA-02.2 | `test_ca_02_2_*`: en `prod`, con un JWT armado en la prueba (firma cualquiera), el corte queda con su `email` en `creado_por`; en local, con `ADMIN_LOCAL` | moto |
| CA-02.3 | `tests/test_admin.py::test_ca_02_3_*`: lista los cortes del mes actual y del siguiente ordenados por `inicio`, no los de otros meses, con horas de Colombia, nombres de barrios, estado y fuente; "Editar" y "Cancelar" solo donde corresponde; el formulario trae las casillas por comuna. Un espía sobre el cliente comprueba que hay `Query` en `por-mes` y ningún `Scan` de `avisacorte-cortes`. `tests/test_cortes.py` cubre la paginación de `de_los_meses` | moto y espía |
| CA-02.4 | `tests/test_admin.py::test_ca_02_4_*`: el corte guardado con todos sus campos (ULID de 26 caracteres, barrios sin repetidos, `programado`, sin `fuente_url` si no vino), un único `aviso` en la cola y 303 a `/admin`. `tests/test_ulid.py`: largo, alfabeto y orden por tiempo | moto |
| CA-02.5 | `tests/test_admin.py::test_ca_02_5_*` (en `prod` con moto `scheduler`): el horario existe con el nombre, el grupo, `at(...)` en `America/Bogota`, el ARN de la cola, el rol, el mensaje `recordatorio` y `ActionAfterCompletion = DELETE`, y el corte guarda `horario`. Con el inicio a menos de `HORAS_RECORDATORIO` horas y 1 minuto, no hay horario, el corte no tiene `horario` y el `aviso` sale igual. `tests/test_horarios.py::test_ca_02_5_*` cubre `cuando_recordar` en el límite de 1 minuto | moto |
| CA-02.6 | `tests/test_formulario_corte.py::test_ca_02_6_*`, parametrizada con cada caso de la lista. `tests/test_admin.py::test_ca_02_6_*`: 422 en HTML con el mensaje junto al campo y los valores escritos, y nada en la tabla, la cola ni los horarios | — y moto |
| CA-02.7 | `tests/test_fechas.py::test_ca_02_7_*`: `2026-12-10T08:00` da `2026-12-10T13:00:00Z` y `2026-12`; el 31 de diciembre a las 20:00 da `2027-01`; ida y vuelta con `para_formulario`; formato de `para_mostrar` | — |
| CA-02.8 | `tests/test_admin.py::test_ca_02_8_*`: el formulario de edición trae los valores en hora de Colombia y las casillas marcadas | moto |
| CA-02.9 | `test_ca_02_9_*`: actualiza los campos y `mes`, conserva `corte_id`, `creado_por` y `estado`; el horario se reemplaza (y no falla si Scheduler ya lo borró); se encola `aviso` si cambian barrios o fechas, y no se encola si solo cambia la descripción; con datos inválidos, 422 y nada cambia, tampoco el horario en Scheduler | moto |
| CA-02.10 | `test_ca_02_10_*`, parametrizada: `corte_id` inexistente o demasiado largo da 404 en las tres rutas; cancelado, ya empezado (editar) y ya terminado (cancelar) dan 409 con el motivo, sin cambios ni mensajes; en `prod`, el 409 deja el horario de Scheduler igual. `tests/test_cortes.py`: la escritura condicional lanza `CorteNoModificable` si el corte se canceló en medio, y `obtener` da `None` sin leer DynamoDB si el `corte_id` no tiene la forma `FORMA_CORTE_ID` | moto |
| CA-02.11 | `test_ca_02_11_*`: estado `cancelado`, horario borrado, un único `cancelacion` y 303; también cuando el corte no tenía horario | moto |
| CA-02.12 | `test_ca_02_12_*`: sin tabla de cortes, sin cola o con Scheduler fallando (`monkeypatch`), cada ruta da 503 en HTML y el log nombra la operación. Estado parcial en las tres rutas que escriben: al registrar, si falla la cola el corte queda con su horario y si falla Scheduler no se encola nada; al editar, si falla la cola el corte y el horario ya cambiaron, si falla borrar el horario queda el anterior y si falla crearlo queda sin horario, sin aviso en ambos casos; al cancelar, si falla Scheduler no sale la `cancelacion` y si falla la cola el corte queda cancelado y sin horario. También con `EndpointConnectionError` | moto y `monkeypatch` |
| CA-02.13 | `tests/test_admin_acceso.py::test_ca_02_13_*`: `POST` con `Origin` de otro sitio o `null` da 403 sin cambios; con el origen de `URL_PUBLICA` o sin `Origin`, pasa; GET no se revisa. Las páginas de `/admin` declaran `same-origin` y las públicas siguen con `no-referrer` | moto |
| CA-02.14 | `tests/test_admin.py::test_ca_02_14_*` con `caplog`: en registro, edición, cancelación y 503, ningún log tiene el correo completo del administrador, y hay una línea con `corte_id`, servicio y número de barrios | moto |

## Riesgos

- **`Origin` y `no-referrer`.** Con `<meta name="referrer" content="no-referrer">`, los navegadores envían `Origin: null` en los `POST` de formularios, y CA-02.13 los rechazaría. Por eso las páginas de `/admin` usan `same-origin`. Las públicas siguen con `no-referrer` (CA-01.15), y sus tokens no pasan por `/admin`.
- **`Origin` en local.** Si se abre la app en `127.0.0.1:8080` en vez de `localhost:8080` (`URL_PUBLICA` local), los `POST` dan 403. Se anota en el `README.md`.
- **Correo en el encabezado.** El ALB pone `email` en `x-amzn-oidc-data` solo si la regla pide el alcance `email` y el cliente de Cognito lo permite. Por defecto pide solo `openid`, y entonces toda petición a `/admin` daría 401. Queda en la tarea F02-T13 de Carlos.
- **Firma sin verificar (decisión 5).** Si algún día una ruta `/admin` llega a la app sin pasar por la regla del ALB (otro listener, una regla mal escrita, una ruta con mayúsculas que el ALB no reconozca), el encabezado se puede inventar. La revisión de la regla queda en la verificación manual de S4-05.
- **Recordatorio en local.** `HorariosLocal` solo escribe en el log, así que en `docker compose` el recordatorio nunca llega a la cola. Para probar F03 en local se encola un `recordatorio` a mano. La prueba de punta a punta del recordatorio es en AWS, con `HORAS_RECORDATORIO=1`.
- **Estados parciales (decisión 4).** Si falla la cola después de guardar, el corte queda sin `aviso`. El administrador lo ve en la lista y lo cancela o lo edita (cambiar una fecha vuelve a encolar el `aviso`).
- **Peticiones fabricadas.** FastAPI lee el cuerpo antes de correr las dependencias del router. En `prod`, un `POST` sin identidad y con un multipart mal formado da 400 en JSON, no 401; y un campo enviado como archivo da el 422 en JSON de F01. Un navegador no envía esas peticiones, y en `prod` no llegan a la app sin pasar por el login del ALB. Se acepta (ver "Fuera" en la spec).
- **Carrera entre editar y cancelar.** Si la edición ya pasó `reemplazar` cuando otro administrador cancela, la cancelación borra el horario, pero la edición lo vuelve a crear y encola un `aviso` después de la `cancelacion`. Se acepta: F03 no debe enviar nada de un corte `cancelado` (propuesta para CA-03.4 en la spec de F03).
- **Plazo.** F02 llega en la semana 4, cuando el plan la ponía en la 3. Son 10 tareas de código y van antes que F03 y F04 para el hito H2.
