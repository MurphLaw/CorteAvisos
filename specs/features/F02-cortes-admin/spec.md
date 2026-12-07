# F02 · Panel de administración de cortes

Estado: Borrador · Responsable: Sam · Historias: HU-04, HU-05, HU-06

## Para qué sirve

Permite registrar en minutos cada corte anunciado y que el aviso y el recordatorio salgan solos. Cubre los puntos 2 y 3 del objetivo final.

## Alcance

- Dentro: `GET /admin`, `POST /admin/cortes`, `POST /admin/cortes/{corte_id}`, `POST /admin/cortes/{corte_id}/cancelar`, creación, cambio y borrado del horario de recordatorio.
- Fuera: roles distintos de administrador, carga masiva de cortes, lectura automática de anuncios.

## Criterios de aceptación

- **CA-02.1** Dado un usuario sin sesión de Cognito, cuando pide `/admin`, entonces el ALB lo lleva al login y la app nunca recibe la petición. En local (`APP_ENV=local`), la app usa un administrador simulado. La prueba automática verifica que la app rechaza con 401 una petición a `/admin` sin el encabezado `x-amzn-oidc-data` cuando `APP_ENV=prod`.
- **CA-02.2** Dado un formulario con servicio (`agua` o `energia`), al menos un barrio del catálogo, inicio futuro, fin posterior al inicio y descripción, cuando se envía, entonces se guarda el corte con estado `programado`, se encola un `aviso` y se redirige a `/admin`.
- **CA-02.3** Dado un corte cuyo inicio está a más de `HORAS_RECORDATORIO` horas, cuando se registra, entonces se crea un horario único en el grupo `SCHEDULER_GRUPO` para `inicio − HORAS_RECORDATORIO`, con destino la cola y el mensaje `recordatorio`, que se borra solo al ejecutarse. Si el inicio está más cerca, no se crea el horario.
- **CA-02.4** Dado un formulario inválido (fin antes del inicio, inicio en el pasado, barrio inexistente, servicio desconocido), cuando se envía, entonces se muestra el error junto al campo y no se guarda ni se encola nada.
- **CA-02.5** Dado un corte `programado`, cuando se edita su horario, entonces se actualiza el corte y se reemplaza el horario de recordatorio.
- **CA-02.6** Dado un corte `programado`, cuando se cancela, entonces pasa a `cancelado`, se borra su horario y se encola una `cancelacion`.
- **CA-02.7** `/admin` lista los cortes del mes actual y del siguiente, ordenados por inicio, en hora de Colombia.

## Reglas y validaciones

- `corte_id` es un ULID generado por la app.
- `creado_por` toma el correo del administrador según el encabezado del ALB.
- Las horas se ingresan en hora de Colombia y se guardan en UTC.

## Dependencias

- Infraestructura: tabla `avisacorte-cortes`, cola, grupo y rol de Scheduler, Cognito y regla del ALB (I03).
- F03 procesa `aviso`, `recordatorio` y `cancelacion`.
- F01 dejó en `create_app()` un manejador global de `RequestValidationError` que responde 422 con `{"mensaje": …}` en JSON. Al planificar F02 hay que decidir si los formularios de `/admin` lo usan o necesitan otra respuesta (por ejemplo, volver a mostrar el formulario con el error). Los errores de AWS, en cambio, no tienen manejador global: las páginas públicas de F01 los capturan una por una (CA-01.17), así que las rutas de `/admin` deben decidir su propia respuesta.

## Preguntas abiertas

- [NECESITA ACLARACIÓN] Al editar barrios o fechas de un corte ya avisado, ¿se reenvía un aviso de "corte actualizado"?
