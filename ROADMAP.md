# Hoja de ruta de AvisaCorte

Única hoja de ruta del proyecto. La editan Sam y Carlos, y Claude Code la mantiene al día con `/hoja-de-ruta`. Las fechas suponen que la semana 1 empieza el lunes 16 de noviembre de 2026; ajústenlas a la fecha real de la presentación.

Formato de cada tarea: `- [ ] **ID** · Responsable · Descripción · ref: <spec>`. Se marca `[x]` al terminar, con evidencia (pruebas verdes o criterios de infraestructura cumplidos).

Hitos:

- **H1 · fin de la semana 1**: SES fuera del sandbox. Si no llega, la demo usa correos verificados.
- **H2 · fin de la semana 4**: demo de punta a punta en `cortes.tu-dominio.com`. Este hito no se mueve.
- **H3 · semana 6**: presentación.

## Semana 1 · Fundaciones (16–22 nov)

- [ ] **S1-01** · Sam · Activar MFA en root y el acceso de usuarios IAM a la facturación · ref: specs/infra/I01-cuenta-y-accesos.md
- [ ] **S1-02** · Sam · Crear el usuario de Carlos con `infra/iam/crear-usuario-carlos.sh` y entregarle sus credenciales · ref: infra/iam/README.md
- [ ] **S1-03** · Carlos · Primer ingreso: cambiar contraseña, activar MFA y probar las barandas (Lightsail, otra región, DNS fuera de `cortes.`) · ref: specs/infra/I01-cuenta-y-accesos.md
- [ ] **S1-04** · Carlos · Presupuesto de USD 35 en AWS Budgets con alertas al 50, 80 y 100 % y etiqueta `proyecto` activada para costos · ref: specs/infra/I01-cuenta-y-accesos.md
- [ ] **S1-05** · Carlos · Verificar `cortes.tu-dominio.com` en SES con DKIM y DMARC, y solicitar la salida del sandbox (pasos en `infra/consola/F03-T13-ses.md`) · ref: specs/infra/I02-dominio-y-correo.md
- [ ] **S1-06** · Sam · Crear el repositorio en GitHub con este kit, rama `main` protegida y a Carlos como colaborador
- [ ] **S1-07** · Sam y Carlos · Revisar las specs F01–F04 con `/especificar`, responder las preguntas abiertas y aprobarlas · ref: specs/features/
- [x] **S1-08** · Sam · Definir la fuente del catálogo de barrios y comunas, y preparar la semilla · ref: specs/features/F01-suscripcion/spec.md
- [x] **S1-09** · Sam · Esqueleto de la app: FastAPI, `docker compose` con DynamoDB Local y ElasticMQ, pytest, ruff y `uv` (F00, 17 tareas) · ref: specs/features/F00-fundaciones/tasks.md
- [ ] **S1-10** · Carlos y Sam · Decidir la herramienta de infraestructura y aceptar o ajustar el ADR-0004 · ref: specs/decisiones/ADR-0004-terraform.md

## Semana 2 · Suscripciones (23–29 nov)

- [ ] **S2-01** · Sam · `/implementar` F01: suscripción, confirmación y baja (16 tareas de código, F01-T01 a F01-T10 y F01-T13 a F01-T18, y 2 de Carlos) · ref: specs/features/F01-suscripcion/tasks.md
- [ ] **S2-02** · Sam · `ci.yml` (pruebas e imagen en cada PR), `deploy.yml` conectado (pruebas y Lambda; web apagada hasta S4-01) e imagen sin root con `--proxy-headers` (X-06): I04-T01 a I04-T06 · ref: specs/infra/I04-tasks.md
- [ ] **S4-02** · Carlos · Proveedor OIDC de GitHub y rol `avisacorte-despliegue` (adelantada a la semana 2 por Sam, 2026-12-14): I04-T07 · ref: specs/infra/I04-tasks.md
- [ ] **S2-03** · Carlos · Explorar DynamoDB y SSM en la consola, y validar el modelo de datos con Sam · ref: specs/02-arquitectura.md
- [ ] **S2-04** · Carlos · Tablas e índices, parámetro de la clave de tokens y carga del catálogo, en consola y CloudShell (pasos en `infra/consola/S2-04-tablas-y-clave.md`; bucket de estado postergado, ajuste al ADR-0004) · ref: specs/infra/I03-plataforma-de-la-app.md

## Semana 3 · Cortes y avisos (30 nov–6 dic)

- [ ] **S3-01** · Sam · `/implementar` F02: panel de cortes y horarios de recordatorio (13 tareas de código, F02-T01 a F02-T10 y F02-T15 a F02-T17, y 4 de Carlos, F02-T11 a F02-T14) · ref: specs/features/F02-cortes-admin/tasks.md
- [ ] **S3-02** · Sam · `/implementar` F03: Lambda notificador con fan-out (10 tareas de código, F03-T01 a F03-T10, 3 de Carlos, F03-T11 a F03-T13, y la verificación en AWS, F03-T14) · ref: specs/features/F03-notificaciones/tasks.md
- [ ] **S3-03** · Sam · `/planificar` y `/implementar` F04: consulta pública y `/health` · ref: specs/features/F04-consulta-publica/
- [ ] **S3-04** · Carlos · Terraform `app/`: ECR, cola y DLQ, Lambda, grupo y rol de Scheduler, pool de Cognito · ref: specs/infra/I03-plataforma-de-la-app.md
- [ ] **S3-05** · Carlos · Certificado de ACM para `cortes.tu-dominio.com` validado en Route 53 · ref: specs/infra/I02-dominio-y-correo.md

## Semana 4 · Despliegue en AWS (7–13 dic)

- [ ] **S4-01** · Carlos · Terraform `app/`: ALB con HTTPS y regla de Cognito en `/admin`, clúster y servicio de ECS, alias en Route 53 · ref: specs/infra/I03-plataforma-de-la-app.md
- [ ] **S4-03** · Sam · Encender el trabajo `web` de `deploy.yml` (imagen a ECR y servicio de ECS) y probar el rollback una vez: I04-T09 e I04-T10 · ref: specs/infra/I04-tasks.md
- [ ] **S4-04** · Sam · Ajustes para la nube: configuración por variables de entorno, logs JSON, identidad del ALB en `/admin` · ref: specs/02-arquitectura.md
- [ ] **S4-05** · Sam y Carlos · `/verificar` de F01–F04 y demo de punta a punta en el subdominio (hito H2) · ref: specs/01-producto.md

## Semana 5 · Operación y escala (14–20 dic)

- [ ] **S5-01** · Carlos · Autoscaling de 1 a 4 tareas al 60 % de CPU · ref: specs/infra/I05-observabilidad-y-escala.md
- [ ] **S5-02** · Carlos · Alarmas, tema SNS de alertas y dashboard `avisacorte`; Container Insights solo estas dos semanas · ref: specs/infra/I05-observabilidad-y-escala.md
- [ ] **S5-03** · Sam · Script de Locust, prueba de carga de 10 minutos y video de respaldo · ref: specs/infra/I05-observabilidad-y-escala.md
- [ ] **S5-04** · Sam · Métricas de negocio en los logs: suscripciones confirmadas, cortes publicados, correos enviados · ref: specs/02-arquitectura.md

## Semana 6 · Cierre (21–27 dic)

- [ ] **S6-01** · Sam y Carlos · Presentación con la plantilla del curso: problema, arquitectura, demo y costos
- [ ] **S6-02** · Sam y Carlos · Ensayo completo de la demo con el guion de `specs/01-producto.md`
- [ ] **S6-03** · Carlos · Después de presentar: bajar el servicio y el ALB, apagar Container Insights y revisar la factura · ref: specs/infra/I05-observabilidad-y-escala.md

## Faltantes y decisiones abiertas

Trabajo detectado que aún no tiene semana, o decisiones pendientes.

- [ ] **X-01** · Sam · Confirmar con el profesor que el proyecto no necesita un componente de ML
- [ ] **X-02** · Sam y Carlos · Nombre definitivo de la app y del subdominio
- [x] **X-03** · Sam · Responder las preguntas abiertas de F03 (formato del correo). Las de F01 se resolvieron el 2026-12-06, las de F02 (aviso de corte actualizado) el 2026-12-07 y las de F03 el 2026-12-13: texto plano, barrios del corte y `CORREOS_POR_SEGUNDO`
- [x] **X-04** · Sam · F02: decidir `ActionAfterCompletion=DELETE` en los horarios únicos, o borrar y recrear al editar. Hoy los horarios quedan en el grupo después de dispararse, y reusar el nombre da `ConflictException`. Decidido: `DELETE` al ejecutarse y borrar y recrear al editar (decisión 1 de F02) · ref: specs/features/F02-cortes-admin/spec.md
- [x] **X-05** · Sam · F01: decidir si `nombre` y `comuna` vacíos invalidan el catálogo. Decidido: sí, en CA-01.16 de F01 · ref: specs/features/F01-suscripcion/spec.md
- [x] **X-06** · Sam y Carlos · I03/I04: imagen de la app sin root, y `uvicorn` con `--proxy-headers`/`--forwarded-allow-ips` detrás del ALB para que las URLs salgan en `https`. Hecho en I04-T01 (CA-I04.12); la comprobación detrás del ALB queda en I04-T09 · ref: specs/infra/I03-plataforma-de-la-app.md
- [x] **X-07** · Sam · I04: empaquetar `lambda/` con la carpeta `notificador/` en la raíz del zip, y handler `notificador.handler.handler`; F03 arma `handler.DEPENDENCIAS` (con el correo) en la primera invocación. Hecho en I04-T02 (`scripts/empaquetar_lambda.py`); el handler lo fija Carlos en F03-T11 · ref: specs/infra/I04-entrega-continua.md
- [ ] **X-08** · Sam · Menores de F00 · ref: specs/features/F00-fundaciones/plan.md
  - `notificador-local` no revisa la respuesta de `delete_message_batch`.
  - `arn_de_cola` toma la región de `AWS_REGION` y no de la URL.
  - La guardia de CA-00.17 no ve imports dinámicos (`importlib`).
  - En S4-04 (logs JSON), el logger `app` tiene `propagate=True`: si se agrega un handler en la raíz, cada línea saldrá dos veces.
- [x] **X-09** · Sam · F03: copia del módulo de tokens en `lambda/notificador/tokens.py`, con una prueba que firma con una copia y verifica con la otra (`app/tokens.py`), y lectura de la clave de SSM en la Lambda. Hecho en F03-T01 y F03-T04 · ref: specs/features/F01-suscripcion/plan.md
- [ ] **X-11** · Carlos · Revisar y aceptar el ADR-0006 (`Scan` del catálogo, una vez por proceso) y los ajustes a I03: clave de tokens en base64 sin decodificar y `APP_ENV=prod` explícito en la tarea de ECS · ref: specs/decisiones/ADR-0006-scan-del-catalogo.md
- [ ] **X-10** · Carlos y Sam · Cargar `datos/barrios.csv` en la tabla real `avisacorte-barrios`. Decidido (Sam, 2026-12-14): script de carga para `prod` que Carlos corre en CloudShell, spec F05 aprobada · ref: specs/features/F05-carga-del-catalogo/spec.md

## Bitácora

Una línea por cierre o cambio importante: fecha, ID y qué pasó.

- 2026-11-16 · Kit de arranque SDD creado: constitución, specs, skills y hoja de ruta.
- 2026-11-16 · S1-09 · Spec F00-fundaciones en revisión (esqueleto del proyecto); preguntas resueltas: puertos solo para horarios y correo, `notificador-local` en compose, ID F00.
- 2026-11-16 · S1-09 · F00 aprobada por Sam; plan y 12 tareas escritos; `02-arquitectura.md` actualizado (desarrollo local).
- 2026-11-16 · F00-T01 · Proyecto `uv` con Python 3.12, ruff y pytest; 1 prueba verde, ruff sin errores.
- 2026-11-16 · F00-T02 · `Settings` con valores locales y validación de `prod`; 12 pruebas verdes.
- 2026-11-16 · F00-T03 · `create_app()` y `GET /health` sin dependencias de AWS; 15 pruebas verdes.
- 2026-11-16 · F00-T04 · Clientes de DynamoDB y SQS con endpoint configurable; 18 pruebas verdes.
- 2026-11-16 · F00-T05 · Puerto de horarios (local y Scheduler) elegido en `create_app()`; 24 pruebas verdes.
- 2026-11-16 · F00-T06 · Guardia del invariante 3: ninguna parte de `app/` crea un cliente de SES; 31 pruebas verdes.
- 2026-11-16 · F00-T07 · Script local que crea las tablas e índices on-demand, solo con `APP_ENV=local`; 34 pruebas verdes.
- 2026-11-16 · F00-T08 · Carga y validación de `barrios.csv` (slug, repetidos, vacíos, encabezado); 40 pruebas verdes.
- 2026-11-16 · F00-T09 · Esqueleto del `handler` del notificador con respuesta parcial de lote; 44 pruebas verdes.
- 2026-11-16 · F00-T10 · Adaptadores de correo de la Lambda (log enmascarado y SES); 53 pruebas verdes.
- 2026-11-16 · F00-T11 · `notificador-local`: vuelta de lectura que llama al `handler` y respeta `batchItemFailures`; 58 pruebas verdes.
- 2026-11-16 · S1-08 · Catálogo `datos/barrios.csv` (342 barrios y sectores, 22 comunas) generado desde el Divipola de Planeación Municipal con `scripts/datos/generar_barrios.py`; fuente en `datos/README.md`.
- 2026-11-16 · F00-T12 · Docker, compose y ElasticMQ; verificación manual CA-00.12 con el catálogo real. Contrato de `avisacorte-barrios` ampliado con `codigo_oficial` y `tipo`. 64 pruebas verdes. F00 completa (S1-09).
- 2026-11-16 · `.gitattributes` con `eol=lf`: saltos de línea LF en todos los clones, también en Windows.
- 2026-11-16 · F00-T13 a F00-T17 · Correcciones del primer `/verificar`: correo local conectado al arrancar `notificador-local`, log visible de la app, sin `/docs`, guardia de imports de la Lambda (CA-00.16 y CA-00.17 nuevos); faltantes X-04 a X-08. 82 pruebas verdes.
- 2026-11-16 · F00 · `/verificar` aprobado en la segunda revisión de `revisor-spec`, sin hallazgos bloqueantes ni importantes. Spec en estado "Implementada".
- 2026-12-06 · S1-07 · Spec F01 refinada y en revisión: 15 criterios (antes 7), con formato de token, idempotencia, clave local y catálogo en memoria; 3 preguntas abiertas.
- 2026-12-06 · S1-07 · F01 aprobada por Sam: límite de 5 barrios, clave fija en local y validación de `nombre` y `comuna` en el catálogo (CA-01.16, cierra X-05). Faltan F02–F04.
- 2026-12-06 · S2-01 · F01 planificada: `plan.md` y `tasks.md` (F01-T01 a F01-T12); contratos de `POST /api/suscripciones`, códigos de `/confirmar` y `/baja` y formato del token en `02-arquitectura.md`; faltantes X-09 (tokens en la Lambda) y X-10 (catálogo en AWS).
- 2026-12-06 · F01-T01 · El cargador del catálogo rechaza filas con `nombre` o `comuna` vacíos (CA-01.16); 86 pruebas verdes.
- 2026-12-06 · F01-T02 · `app/tokens.py`: firma y verificación HMAC con biblioteca estándar, formato fijado para F03 (CA-01.10, CA-01.11); 118 pruebas verdes.
- 2026-12-06 · F01-T03 · Clave de tokens: constante en local, SSM `SecureString` descifrado una vez al arrancar en `prod` (CA-01.12); moto con `ssm`; 123 pruebas verdes.
- 2026-12-06 · F01-T04 · Catálogo de barrios en memoria: una lectura por proceso, paginada y segura entre hilos, orden por comuna y por nombre sin tildes (CA-01.14); 132 pruebas verdes.
- 2026-12-06 · F01-T05 · Repositorio de suscripciones (guardar sin tocar las confirmadas, confirmar sin crear, baja por `por-email`) y cola; formato de fecha UTC fijado en `02-arquitectura.md`; 160 pruebas verdes.
- 2026-12-06 · F01-T06 · `POST /api/suscripciones`: 202, 422 con el motivo en español, 503 si fallan DynamoDB o SQS, y una sola lectura del catálogo (CA-01.1 a CA-01.6, CA-01.14); 183 pruebas verdes.
- 2026-12-06 · F01-T07 · `GET /confirmar` (200, 404, 400) y `GET /baja` (200, 400) con plantillas Jinja2; dependencia `jinja2` (CA-01.7 a CA-01.10); 203 pruebas verdes.
- 2026-12-06 · F01-T08 · `GET /` con el formulario (casillas por comuna y `fetch` a la API) y el pie que cita el Divipola (CA-01.13, CA-01.14); 209 pruebas verdes.
- 2026-12-06 · F01-T09 · Logs sin correos completos ni tokens: `FiltroTokens` en el log de acceso de uvicorn (comprobado con uvicorn real) y `configurar_logs()` en `app/logs.py` (CA-01.15); 220 pruebas verdes.
- 2026-12-06 · F01-T10 · Verificación manual en `docker compose` con el catálogo real: suscripción, confirmación, baja y logs según la spec; procedimiento en `README.md`. Falta el clic en un navegador real, así que F01-T10 sigue abierta. Quedan F01-T11 y F01-T12 (Carlos).
- 2026-12-06 · F01 · `/verificar`: pruebas y lint verdes, 16/16 criterios con prueba; `revisor-spec` no aprueba todavía (Scan del catálogo sin ADR, F01-T10 incompleta, `t` sin tipo en el contrato de tokens). Spec sigue en "Aprobada".
- 2026-12-06 · F01-T13 a F01-T17 · Correcciones del primer `/verificar`: ADR-0006 (Scan del catálogo, falta Carlos), contrato de tokens precisado, CA-01.17 (503 en español en las páginas), `no-referrer`, motivo del 422 recortado, horas del recordatorio configurables y trazabilidad; faltante X-11. 228 pruebas verdes.
- 2026-12-06 · F01 · Segundo `/verificar`: las correcciones resuelven los hallazgos y el código no tiene bloqueantes (228 pruebas verdes, 17/17 criterios con prueba). Falta para "Implementada": F01-T10 (clic en el navegador, Sam) y X-11 (ADR-0006, Carlos). Quedan menores: manejador global del 503, prueba de `BotoCoreError` y de `t` con decimales, y trazabilidad del plan.
- 2026-12-06 · F01-T18 · Correcciones del segundo `/verificar`: 503 en HTML solo en las páginas públicas (sin manejador global), log con la operación de AWS, `t` fuera de rango da 400, pruebas de `BotoCoreError` y de `t` con decimales, y trazabilidad al día; 236 pruebas verdes.
- 2026-12-07 · S1-07 · Spec F02 refinada y en revisión: 14 criterios (antes 7), con ruta nueva `GET /admin/cortes/{corte_id}`, nombre fijo del horario y `ActionAfterCompletion = DELETE` (propuesta para cerrar X-04), cortes editables y cancelables, 503 por paso y orden de los pasos; 3 preguntas abiertas (re-aviso al editar, firma del JWT del ALB, `Origin` contra CSRF).
- 2026-12-07 · S1-07 · Preguntas de F02 resueltas por Sam: al editar se encola otra vez el `aviso` si cambian barrios o fechas (X-03, parte de F02), la app no verifica la firma del JWT del ALB (riesgo aceptado, trabajo futuro) y se comprueba `Origin` contra CSRF (CA-02.13). Spec sigue en revisión, sin preguntas abiertas.
- 2026-12-07 · S1-07 · F02 aprobada por Sam, con las decisiones 1 a 7 (cierra X-04). Faltan F03 y F04.
- 2026-12-07 · S3-01 · F02 planificada: `plan.md` y `tasks.md` (F02-T01 a F02-T14); contratos de `/admin` (ruta `GET /admin/cortes/{corte_id}`, formulario, códigos, identidad sin firma, `Origin`), flujo de publicación, edición y cancelación, y horario con `ActionAfterCompletion = DELETE` en `02-arquitectura.md`. Para Carlos: alcance `openid email` en la regla `/admin*` (F02-T13) y permisos de Scheduler en el rol web (F02-T14).
- 2026-12-07 · F02-T01 · `app/fechas.py`: hora de Colombia a UTC, `mes` del inicio en UTC, formato del formulario y en español para mostrar; `HORA_COLOMBIA` y `a_texto_utc` pasan allí (CA-02.7); 252 pruebas verdes.
- 2026-12-07 · F02-T02 · `app/ulid.py` (ULID con biblioteca estándar) y repositorio `app/cortes.py`: crear sin pisar, obtener, reemplazar y cancelar solo si sigue `programado` (`CorteNoModificable`), lista paginada por `por-mes` ordenada por inicio, y reglas de editable y cancelable con su motivo (CA-02.3, CA-02.4, CA-02.10, CA-02.11); 278 pruebas verdes.
- 2026-12-07 · F02-T03 · `app/formulario_corte.py`: `validar_corte` con todos los casos de CA-02.6 (errores por campo, todos a la vez), barrios sin repetidos y fechas de Colombia a UTC (CA-02.7); 303 pruebas verdes.
- 2026-12-07 · F02-T04 · Horarios: `ActionAfterCompletion=DELETE`, `borrar` sin error si el horario ya no existe, `cuando_recordar` con margen de 1 minuto y `programar_recordatorio`; `mensaje_corte` para `aviso`, `recordatorio` y `cancelacion` (CA-02.5); 318 pruebas verdes.
- 2026-12-07 · F02-T05 · `GET /admin`: cortes del mes actual y del siguiente por `por-mes` (sin `Scan`), horas de Colombia, enlaces de editar y cancelar según CA-02.10, formulario de corte nuevo; parcial `_barrios.html` compartido con la portada (HTML de F01 idéntico); `app.state.cortes` y `app.state.reloj` (CA-02.3); 327 pruebas verdes.
- 2026-12-07 · F02-T06 · `app/acceso.py`: correo del JWT de `x-amzn-oidc-data` sin verificar la firma, 401 en `prod` sin identidad, administrador simulado en local, 403 a `POST` con otro `Origin` (también `null`); `/admin` con referrer `same-origin` y las públicas con `no-referrer` (CA-02.1, CA-02.2, CA-02.13); 357 pruebas verdes.
- 2026-12-07 · F02-T07 · `POST /admin/cortes`: guarda el corte con `creado_por` del ALB, crea el horario de recordatorio (o ninguno si el inicio está cerca), encola el `aviso` y redirige con 303; 422 con el formulario, los errores y los valores; 403 con otro `Origin`; dependencia `python-multipart` (CA-02.2, CA-02.4, CA-02.5, CA-02.6); 377 pruebas verdes.
- 2026-12-08 · F02-T08 · Edición: `GET /admin/cortes/{corte_id}` con el formulario lleno en hora de Colombia y `POST` que actualiza campos y `mes`, reemplaza el horario (sin error si Scheduler ya lo borró) y re-encola el `aviso` solo si cambian el conjunto de barrios o las fechas; 404 y 409 con el motivo, también si lo cancelan mientras se edita; la lectura del formulario es una dependencia compartida (CA-02.8, CA-02.9, CA-02.10); 405 pruebas verdes.
- 2026-12-08 · F02-T09 · Cancelación en `POST /admin/cortes/{corte_id}/cancelar` (estado `cancelado`, horario borrado, `cancelacion` encolada; 404 y 409, también si otro la cancela a la vez); 503 en todas las rutas de `/admin` con `RutaAdmin` (tabla, cola, Scheduler y conexión, con el estado parcial de cada paso); logs con el correo enmascarado y una línea por registro, edición y cancelación (CA-02.10, CA-02.11, CA-02.12, CA-02.14); 431 pruebas verdes.
- 2026-12-08 · F02-T10 · Verificación manual en `docker compose` con el catálogo real y `curl`: registro, horario en el log, `aviso`, 422, 403 por `Origin`, edición con y sin re-aviso, cancelación, 404 y 409, logs sin correos; procedimiento en `README.md`. Falta el recorrido con clics en un navegador real, así que F02-T10 sigue abierta.
- 2026-12-08 · F02 · Primer `/verificar`: 431 pruebas verdes, ruff sin errores, 14/14 criterios con prueba e invariantes en orden. El revisor-spec no encontró bloqueantes. Hallazgo importante: una fecha fuera de rango (`9999-12-31T23:00`) da 500 en vez de 422 (CA-02.6). Menores: erratas del README ("Registrar corte", `Scan` de depuración), plan desalineado en tres puntos, `\r\n` contra `maxlength=500`, `corte_id` sin validar, pruebas de 401/422/409/estado parcial más estrictas, redacción de CA-02.12, CA-02.14 y del estado parcial, y la carrera editar/cancelar (se resuelve en F03). Falta para "Implementada": correcciones, F02-T10 (clics, Sam) y X-11 (Carlos). Correcciones en F02-T15 a F02-T17.
- 2026-12-08 · F02-T15 · Correcciones de código del primer `/verificar`: una fecha fuera de rango en UTC da 422 y no 500; la descripción cambia CRLF por LF antes de medir (coincide con `maxlength` del navegador); un `corte_id` de más de 26 caracteres o con algo distinto de mayúsculas y dígitos da 404 sin leer DynamoDB (CA-02.6, CA-02.10); arquitectura y plan al día; 443 pruebas verdes.
- 2026-12-08 · F02-T16 · Pruebas más estrictas del primer `/verificar`: sin identidad, los tres `POST` con formulario válido no cambian tabla, cola ni horarios; el 422 de edición y el 409 en `prod` dejan el horario de Scheduler igual; estado parcial al editar (falla la cola, borrar o crear el horario) y al cancelar (falla la cola). Las de estado parcial fallan si se altera el orden de los pasos (comprobado). Sin cambios de código (CA-02.1, CA-02.9, CA-02.10, CA-02.12); 454 pruebas verdes.
- 2026-12-08 · F02-T17 · Documentos del primer `/verificar`: README ("Registrar corte" y `get_item` en vez de `Scan`), plan alineado con el código (dependencias en el router, `_formulario_corte.html`, 503 en `admin_mensaje.html`, riesgos de peticiones fabricadas y de la carrera editar/cancelar), spec con CA-02.12 y CA-02.14 precisados, estados parciales, `RutaAdmin` y peticiones fabricadas en "Fuera"; propuesta en F03 para ampliar CA-03.4 a `aviso`. Sin cambios de comportamiento.
- 2026-12-08 · F02 · Segundo `/verificar`: 454 pruebas verdes, ruff sin errores, 14/14 criterios con prueba, invariantes en orden. El revisor-spec da por resueltos o aceptados por escrito los 13 hallazgos del primero y no encuentra bloqueantes ni importantes. Quedan 6 menores: `Scan` en el procedimiento de F01 del README, quién aprobó las precisiones de la spec, fila de `cortes.py` en el plan sin `FORMA_CORTE_ID`, `fromisoformat` más laxo que el contrato de fechas, IDs con guion en pruebas y prueba de Scheduler al cancelar sin revisar el horario. Falta para "Implementada": F02-T10 (clics, Sam) y X-11 (Carlos); para desplegar, F02-T11 a F02-T14 (Carlos).
- 2026-12-13 · S1-07 · Spec F03 refinada y en revisión: 18 criterios (antes 7), con forma de los mensajes, fan-out sin `Scan`, nada de un corte `cancelado` (propuesta de F02), ritmo de envío para la cuota de SES, tokens con prueba de interoperabilidad (X-09), clave y adaptador de correo al cargar la Lambda, logs y verificación manual en local y en AWS; 5 decisiones propuestas y 3 preguntas abiertas (texto plano, barrios del correo, variable `CORREOS_POR_SEGUNDO`).
- 2026-12-13 · S1-07 · Preguntas de F03 resueltas por Sam: correos en texto plano (cierra X-03), el correo nombra los barrios del corte sin cambiar el mensaje `correo`, y variable nueva `CORREOS_POR_SEGUNDO` (1 en sandbox). Spec sigue en revisión, sin preguntas abiertas.
- 2026-12-13 · S1-07 · F03 aprobada por Sam, con las decisiones 1 a 8. Falta F04.
- 2026-12-13 · S3-02 · F03 planificada: `plan.md` y `tasks.md` (F03-T01 a F03-T14); en `02-arquitectura.md`, la variable `CORREOS_POR_SEGUNDO`, la sección "Correos", cómo procesa la Lambda cada mensaje y `notificador-local` con las tablas. Para Carlos: timeout de 30 segundos (ajuste a CA-I03.6) y permisos del rol de la Lambda (ajuste a CA-I03.12), en F03-T11 y F03-T12.
- 2026-12-13 · F03-T01 · `lambda/notificador/tokens.py`, copia de `app/tokens.py`, con pruebas de interoperabilidad en los dos sentidos para `confirmar` y `baja`, otra clave y la vigencia de 48 h (CA-03.13); 462 pruebas verdes.
- 2026-12-13 · F03-T02 · `lambda/notificador/fechas.py`: `para_mostrar` (copia de la app, comparada con ella) y `dia_para_asunto` en hora de Colombia, también el 31 de diciembre que en UTC es otro año (CA-03.9); 475 pruebas verdes.
- 2026-12-13 · F03-T03 · `lambda/notificador/textos.py`: asunto y cuerpo en texto plano de confirmación, aviso, recordatorio y cancelación, `lugar` con uno, dos o más barrios, "energía" y fuente opcional; dataclass `Corte` en `datos.py` (CA-03.3, CA-03.9); 489 pruebas verdes.
- 2026-12-13 · F03-T04 · `lambda/notificador/dependencias.py`: configuración de la Lambda (tablas, cola, `URL_PUBLICA`, clientes con endpoints locales), clave de SSM leída una vez y descifrada en `prod` o la de la app en local, `CorreoSES` en `prod` y error que nombra la variable que falta; `Ritmo` en `correo.py` con `CORREOS_POR_SEGUNDO` (CA-03.12, CA-03.14, CA-03.15). Cierra X-09. 513 pruebas verdes.
- 2026-12-13 · F03-T05 · Lecturas de la Lambda en `datos.py`: corte por `GetItem` consistente, nombres de barrios con `BatchGetItem` en grupos de 100 (reintenta `UnprocessedKeys` hasta 5 veces; un barrio que no está muestra su `barrio_id`) y confirmados con `Query` paginado por `barrio_id`, sin `Scan`; datos escritos con los repositorios de la app (CA-03.4, CA-03.6); 525 pruebas verdes.
- 2026-12-13 · F03-T06 · `handler`: valida JSON, `version` (el entero 1) y `tipo`, y los mensajes inválidos fallan con su motivo y el `messageId` para terminar en la DLQ; fallos de AWS con operación y código; nunca el cuerpo en el log; `handler.DEPENDENCIAS` armadas una vez por contenedor en la primera invocación (`notificador-local` las fija al arrancar). Spec F03 precisada: `handler.DEPENDENCIAS` en vez de `handler.CORREO` en CA-03.15 (CA-03.1, CA-03.2, CA-03.14, CA-03.15, CA-03.16); 539 pruebas verdes.
- 2026-12-13 · F03-T07 · Manejador `confirmacion`: valida `email` y `barrios`, lee los nombres, firma el token con `t` = ahora (lo acepta `/confirmar` de la app, 48 h), espera su turno y envía; probado también con SES de moto desde `REMITENTE`; log con el correo enmascarado y sin token. Pruebas de F03 con dependencias sobre moto (`tests/notificador/apoyo.py` y la fixture `deps`). Spec precisada: CA-03.16 vale para SES; en local el correo completo va a la consola a propósito (CA-03.17). (CA-03.2, CA-03.3, CA-03.12, CA-03.16); 551 pruebas verdes.
- 2026-12-13 · F03-T08 · Fan-out de `aviso`, `recordatorio` y `cancelacion`: lee el corte, consulta los confirmados con un `Query` por barrio (sin `Scan`), quita repetidos y encola un `correo` por destinatario en lotes de 10; nada si el estado no corresponde (también el `aviso` tardío de un corte cancelado); `corte_id` inexistente, entrada rechazada por `SendMessageBatch` o fallo de DynamoDB dejan el mensaje fallido; una línea por fan-out sin correos (CA-03.2, CA-03.4 a CA-03.8, CA-03.16); 573 pruebas verdes.
- 2026-12-13 · F03-T09 · Manejador `correo`: valida plantilla, `corte_id` y `email`, lee el corte y no envía `aviso` ni `recordatorio` de un corte ya cancelado; nombres de los barrios, enlace de baja que acepta la app y asunto de su plantilla; probado con SES de moto desde `REMITENTE`; si SES rechaza uno, solo ese falla; 1 s entre envíos con `CORREOS_POR_SEGUNDO=1`; una línea por correo enviado con plantilla y `corte_id`, sin correo ni token (CA-03.2, CA-03.7, CA-03.9 a CA-03.12, CA-03.16); 594 pruebas verdes. Código de F03 completo; falta la verificación en local (F03-T10).
- 2026-12-13 · F03-T10 · `notificador-local` en `docker-compose.yml` con `URL_PUBLICA`, `CORREOS_POR_SEGUNDO` y arranque después de `inicializar`; procedimiento de F03 en `README.md` y frases de F00 a F02 que decían "hasta que F03…" al día. Recorrido con `curl` en `docker compose` y catálogo real: confirmación, aviso en menos de un segundo, recordatorio, cancelación, aviso tardío ignorado, baja y mensaje inválido en la DLQ, sin correos completos en los logs. Falta el recorrido con clics en un navegador (Sam), así que F03-T10 sigue abierta.
- 2026-12-13 · F03-T11 · Guía de consola para Carlos en `infra/consola/F03-T11-lambda-notificador.md`: DLQ, cola con visibilidad de 180 s, grupo de logs de 14 días, Lambda (128 MB, 30 s, concurrencia 1, variables, handler), código desde CloudShell, disparador con *Report batch item failures* y verificación. Necesita antes el rol `avisacorte-notificador` (F03-T12) y, para la prueba, el parámetro de S2-04. Plan B si la cuenta no deja reservar concurrencia (límite de 10): concurrencia máxima 2 en el disparador y `CORREOS_POR_SEGUNDO=0.5`.
- 2026-12-13 · F03-T12 · Guía para Carlos en `infra/consola/F03-T12-rol-notificador.md` y políticas `infra/iam/politicas/avisacorte-notificador-confianza.json` y `-permisos.json` (con `__CUENTA__` y `__SUBDOMINIO__`): rol en `/avisacorte/` con el límite, creado desde CloudShell; solo lectura en DynamoDB sin `Scan`, la cola, `ses:SendEmail` solo desde `avisos@` (recurso `identity/*` por el sandbox), un parámetro de SSM y sus logs. Las 13 acciones caben en `avisacorte-limite-permisos`.
- 2026-12-13 · F03-T13 y S1-05 · Guía para Carlos en `infra/consola/F03-T13-ses.md`: identidad de dominio con Easy DKIM publicado en Route 53, DMARC `p=none`, destinatarios verificados (Sam, Carlos y el profesor), solicitud de salida del sandbox con el texto del caso de uso, verificación (DKIM y DMARC en PASS) y qué no tocar. S1-05 está atrasada desde la semana 1: la solicitud debería enviarse ya.
- 2026-12-14 · S2-04 · Decisión de Sam: tablas, índices y clave de tokens en consola y CloudShell, no en Terraform (ajuste propuesto al ADR-0004, falta Carlos en S1-10; bucket de estado postergado). Guía para Carlos en `infra/consola/S2-04-tablas-y-clave.md`: tres tablas on-demand con protección contra borrado, índices `por-email` y `por-mes`, clave generada y guardada en un solo comando sin mostrarla, y verificación sin revelarla.
- 2026-12-14 · X-10 · Decisión de Sam: script de carga del catálogo para `prod`. Spec F05 (`specs/features/F05-carga-del-catalogo/spec.md`) en revisión: 8 criterios; valida el CSV con el mismo código que el entorno local (movido a `scripts/datos/catalogo.py`), pide escribir `cargar`, nunca crea ni borra tablas, solo biblioteca estándar y boto3 compatible con Python 3.9 para CloudShell.
- 2026-12-14 · X-10 · F05 aprobada por Sam.
- 2026-12-14 · S2-02 y S4-03 · Spec I04 refinada y en revisión: 12 criterios (antes 6). `ci.yml` con pruebas e imagen en cada PR; `deploy.yml` en cada push a `main` con Lambda primero y web después, encendidos por variables del repositorio (`AWS_ROL_DESPLIEGUE`, `DESPLEGAR_LAMBDA`, `DESPLEGAR_WEB`), para dejar el circuito conectado antes de que exista la infraestructura; permisos mínimos del rol `avisacorte-despliegue` en tabla; prueba de que los workflows no usan llaves y fijan acciones por SHA; X-07 en CA-I04.8 y X-06 propuesto en CA-I04.12. Tres preguntas abiertas: X-06, adelantar S4-02 y la Lambda de S4-03, y visibilidad del repositorio.
- 2026-12-14 · S2-02 y S4-02 · Preguntas de I04 resueltas por Sam: X-06 entra en I04 (CA-I04.12), S4-02 se adelanta a la semana 2 con `deploy.yml` conectado y la Lambda (S2-02 ampliada; S4-03 queda con el trabajo `web` y la prueba de rollback), y el repositorio es público. Spec sigue en revisión, sin preguntas abiertas.
- 2026-12-14 · S2-02 · I04 aprobada por Sam en workflows e imagen; CA-I04.4 y CA-I04.5 (rol OIDC) esperan a Carlos.
- 2026-12-14 · S2-02 · I04 planificada: `specs/infra/I04-plan.md` y `I04-tasks.md` (I04-T01 a I04-T10: 6 de Sam sin AWS, la guía y el rol de Carlos, y 3 que se encienden cuando existan la Lambda y el servicio). En `02-arquitectura.md`, la sección "Despliegue (I04)" con nombres de imagen, task definition, contenedor, roles de la tarea web (propuesta para Carlos) y variables del repositorio. Solo tres acciones externas fijadas por SHA; el resto con la AWS CLI y dos scripts probados (`empaquetar_lambda.py`, `desplegar_web.py`).
- 2026-12-14 · I04-T01 · Imagen sin root (usuario `app`, uid 10001) y `uvicorn` con `--proxy-headers` y `--forwarded-allow-ips "*"`; pruebas del `Dockerfile` en `tests/test_entrega.py` y recorrido de suscripción en `docker compose` con la imagen nueva (cierra X-06). 597 pruebas verdes.
- 2026-12-14 · I04-T02 · `scripts/empaquetar_lambda.py`: zip de la Lambda con `notificador/` en la raíz, solo `.py`, sin `__pycache__` y con fechas fijas (mismo código, mismo zip); prueba de que `notificador.handler` se importa desde el zip (cierra X-07). 603 pruebas verdes.
- 2026-12-14 · I04-T03 · `.github/workflows/ci.yml` con los trabajos `pruebas` (uv 0.11.24, `uv sync --frozen`, ruff y pytest) e `imagen` (`docker build`), sin credenciales de AWS y con acciones fijadas por SHA; pruebas de los workflows en `tests/test_entrega.py`. Suite y ruff en verde en Windows y en Linux (612 pruebas). Falta verlo correr en un PR en GitHub.
- 2026-12-14 · I04-T03 y I04-T04 · `main` subida a GitHub con `ci.yml`, y rama `prueba-ci` con un error de ruff a propósito para ver el check en rojo (no se fusiona). `.github/workflows/deploy.yml`: push a `main` y `workflow_dispatch`, `id-token: write` y `contents: read`, concurrencia `despliegue-prod` sin cancelar, `us-east-1`, trabajo `pruebas` que llama a `ci.yml` y trabajo `lambda` encendido con `DESPLEGAR_LAMBDA = si` (zip, `update-function-code` y `wait function-updated-v2`). 621 pruebas verdes.
