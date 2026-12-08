# F02 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [ ] **F02-T01** · Sam · CA-02.7 · Pruebas de fechas: hora de Colombia a UTC, `mes` del inicio en UTC (incluido el 31 de diciembre), formato del formulario y formato para mostrar; luego `app/fechas.py`, que también recibe `HORA_COLOMBIA` y `a_texto_utc` (los módulos que las usaban las importan de aquí)
- [ ] **F02-T02** · Sam · CA-02.3, CA-02.4, CA-02.10, CA-02.11 · Pruebas de `nuevo_ulid` y del repositorio con moto: crear, obtener, reemplazar y cancelar con condición `programado` (`CorteNoModificable`), `de_los_meses` paginado y ordenado, atributos opcionales que no se escriben, `editable` y `cancelable` con su motivo; luego `app/ulid.py` y `app/cortes.py`
- [ ] **F02-T03** · Sam · CA-02.6, CA-02.7 · Pruebas de `validar_corte` con cada caso inválido y con un formulario válido (barrios sin repetidos, fechas en UTC); luego `app/formulario_corte.py`
- [ ] **F02-T04** · Sam · CA-02.5 · Pruebas de `cuando_recordar` (límite de 1 minuto), de `programar_recordatorio`, de `borrar` (local y Scheduler, sin error si no existe) y de `ActionAfterCompletion` en CA-00.6; luego los cambios en `app/horarios.py` y `mensaje_corte` en `app/cola.py`
- [ ] **F02-T05** · Sam · CA-02.3 · Pruebas de `GET /admin` en local (lista de dos meses, horas de Colombia, enlaces según CA-02.10, formulario con casillas, sin `Scan`); luego `app/rutas/admin.py` con esa ruta, `admin.html`, el parcial `_barrios.html` (también en `inicio.html`, sin cambiar su HTML), `app.state.cortes` y `app.state.reloj` en `create_app()`
- [ ] **F02-T06** · Sam · CA-02.1, CA-02.2, CA-02.13 · Pruebas de acceso (401 en `prod` sin encabezado o con uno ilegible, en las cinco rutas; correo del JWT; administrador simulado en local) y de `Origin` (403 con otro origen o `null`; pasa sin `Origin`; `same-origin` en `/admin` y `no-referrer` en las públicas); luego `app/acceso.py`, los manejadores de 401 y 403, `admin_mensaje.html` y el bloque de referrer en `base.html`. Las rutas que aún no existen se prueban a medida que llegan (T07 a T09)
- [ ] **F02-T07** · Sam · CA-02.2, CA-02.4, CA-02.5, CA-02.6 · Pruebas de `POST /admin/cortes` (corte guardado, un `aviso`, horario en moto `scheduler` con todos sus campos o sin horario si el inicio está cerca, 303; 422 con el formulario, los errores y los valores, sin escribir nada); luego la ruta, `admin_corte.html` y la dependencia `python-multipart`
- [ ] **F02-T08** · Sam · CA-02.8, CA-02.9, CA-02.10 · Pruebas de `GET` y `POST /admin/cortes/{corte_id}` (formulario lleno; campos y `mes` actualizados; horario reemplazado aunque ya no exista; `aviso` solo si cambia el conjunto de barrios, el inicio o el fin; 422; 404 y 409 con su motivo); luego las rutas
- [ ] **F02-T09** · Sam · CA-02.10, CA-02.11, CA-02.12, CA-02.14 · Pruebas de `POST /admin/cortes/{corte_id}/cancelar` (cancelado, horario borrado, un `cancelacion`, 303; 404 y 409), del 503 en todas las rutas de `/admin` (tabla, cola, Scheduler y conexión, con el estado parcial que deja cada uno) y de los logs (correo enmascarado y una línea por registro, edición y cancelación); luego la ruta y el manejo de errores
- [ ] **F02-T10** · Sam · CA-02.3, CA-02.4, CA-02.6, CA-02.9, CA-02.11 (navegador) · Verificación manual en `docker compose` y en un navegador: registrar un corte, ver el `aviso` en `notificador-local` (irá a la DLQ hasta F03) y el horario en el log de la app, provocar un error de formulario, editar y cancelar. Anotar el procedimiento en `README.md` y el resultado aquí

- [ ] **F02-T11** · Carlos · (infra) · Tabla `avisacorte-cortes` con índice `por-mes` (`mes` + `inicio`, proyección completa) → I03 (CA-I03.2), tarea S2-04
- [ ] **F02-T12** · Carlos · (infra) · Grupo de horarios `avisacorte` y rol `avisacorte-scheduler` que solo puede hacer `sqs:SendMessage` en `avisacorte-avisos` → I03 (CA-I03.7), tarea S3-04
- [ ] **F02-T13** · Carlos · (infra) · Pool `avisacorte-admins` con los usuarios de Sam y Carlos y un cliente de aplicación que permita los alcances `openid` y `email`; regla `/admin*` del ALB con `authenticate-cognito` y alcance `openid email`, para que `x-amzn-oidc-data` traiga el correo → I03 (CA-I03.8, CA-I03.10), tareas S3-04 y S4-01
- [ ] **F02-T14** · Carlos · (infra) · Permisos del rol de la tarea web para F02: `dynamodb:PutItem`, `GetItem`, `UpdateItem` y `Query` en `avisacorte-cortes` y su índice; `scheduler:CreateSchedule` y `scheduler:DeleteSchedule` sobre `schedule/avisacorte/*`; `iam:PassRole` solo sobre `avisacorte-scheduler`; `sqs:SendMessage` en la cola → I03 (CA-I03.12), tarea S4-01

Bloqueos:

- Ninguno para implementar F02-T01 a F02-T10: todo corre con moto y `docker compose`.
- El despliegue en AWS depende de F02-T11 a F02-T14 y de la cola (S3-04), todas pendientes. Sin el alcance `email` de F02-T13, toda petición a `/admin` en AWS da 401.
- El aviso, el recordatorio y la cancelación por correo dependen de F03, que todavía está en borrador.
- El recordatorio solo se puede probar de punta a punta en AWS: en local, `HorariosLocal` no encola nada.
