# F01 · Suscripción, confirmación y baja

Estado: Aprobada (Sam, 2026-12-06) · Responsable: Sam · Historias: HU-01, HU-02, HU-03 · Tarea: S2-01

## Para qué sirve

Permite que una persona reciba avisos solo de los barrios que le importan, con su consentimiento explícito (doble confirmación) y con salida fácil. Cubre el punto 1 del objetivo final y el criterio de éxito 5 de la demo ("el enlace de baja elimina la suscripción").

## Alcance

- Dentro:
  - Formulario de suscripción en `GET /`. F04 agrega después a esa página la lista de próximos cortes.
  - `POST /api/suscripciones`: valida, guarda las suscripciones `pendiente` y encola el mensaje `confirmacion`.
  - `GET /confirmar?token=…` y `GET /baja?token=…`.
  - Firma y verificación de los tokens de confirmación y de baja, con la clave de SSM.
  - Lectura del catálogo de barrios desde `avisacorte-barrios`.
  - Enmascarado de correos en los logs de la app.
- Fuera:
  - Enviar el correo de confirmación. Lo hace la Lambda en F03 (CA-03.3), que también firma el token de confirmación y el de baja de cada aviso.
  - Cuentas de usuario, preferencias por servicio (agua o energía), cambio de correo, baja de un solo barrio.
  - Límite de envíos por correo o por IP contra abuso del formulario. Es trabajo futuro: el riesgo en la demo es bajo y SES ya limita la cuota.
  - Borrar las suscripciones `pendiente` que nunca se confirman (TTL). No reciben avisos, porque F03 solo lee las `confirmada`.
  - Rotar la clave de tokens. Rotarla invalida los enlaces de baja de los correos ya enviados.

## Criterios de aceptación

### Suscripción (`POST /api/suscripciones`)

El cuerpo es JSON: `{"email": "ana@ejemplo.com", "barrios": ["san-fernando-viejo", "el-ingenio"]}`.

- **CA-01.1** Dado un correo válido y de 1 a 5 `barrio_id` distintos del catálogo, cuando se envía la petición, entonces:
  - se guarda en `avisacorte-suscripciones` una suscripción con `estado = pendiente` y `creado_en` (UTC, ISO 8601) por cada barrio;
  - se encola en `avisacorte-avisos` un único mensaje `{"version": 1, "tipo": "confirmacion", "email": …, "barrios": [...]}` con el correo normalizado y los barrios de la petición;
  - la respuesta es 202 con `{"mensaje": "Revisa tu correo"}`.
- **CA-01.2** Dado uno de estos casos, cuando se envía la petición, entonces la respuesta es 422 con `{"mensaje": "<motivo en español>"}`, y no se guarda ni se encola nada:
  - un correo con formato inválido o de más de 254 caracteres;
  - ningún barrio;
  - más de 5 barrios distintos;
  - un `barrio_id` que no está en el catálogo;
  - un cuerpo que no es JSON o al que le falta un campo.
- **CA-01.3** Dada una petición que repite un `barrio_id`, cuando se envía, entonces se trata como si viniera una sola vez. El límite de 5 se cuenta después de quitar los repetidos.
- **CA-01.4** Dado un correo con mayúsculas o espacios alrededor (`" Ana@Ejemplo.COM "`), cuando se envía, entonces se guarda y se encola como `ana@ejemplo.com`.
- **CA-01.5** Dada una suscripción ya `confirmada`, cuando el mismo correo se vuelve a suscribir a ese barrio, entonces la suscripción no se duplica ni vuelve a `pendiente`. La respuesta y el mensaje encolado son los mismos de CA-01.1, para no revelar si el correo ya existía. Una suscripción que sigue `pendiente` se mantiene `pendiente` y se vuelve a encolar la confirmación.
- **CA-01.6** Dado que falla la escritura en DynamoDB o el envío a la cola, cuando se procesa la petición, entonces la respuesta es 503 con `{"mensaje": "No pudimos registrar tu suscripción. Intenta de nuevo."}` y se registra el error. Las suscripciones `pendiente` que alcanzaron a guardarse pueden quedar, porque reintentar es idempotente (CA-01.5).

### Confirmación (`GET /confirmar`)

- **CA-01.7** Dado un token de confirmación válido emitido hace menos de 48 h, cuando se abre `/confirmar?token=…`, entonces las suscripciones de ese correo cuyos barrios vienen en el token pasan a `confirmada`, y la respuesta es 200 con una página de éxito que nombra esos barrios. Abrir el mismo enlace otra vez da el mismo resultado.
- **CA-01.8** Dado un token de confirmación válido cuyas suscripciones ya no existen (por ejemplo, porque la persona se dio de baja después), cuando se abre `/confirmar`, entonces no se crea ninguna suscripción y la respuesta es 404 con una página que invita a suscribirse de nuevo. Si existen solo algunas, se confirman esas y se ignoran las demás.

### Baja (`GET /baja`)

- **CA-01.9** Dado un token de baja válido, cuando se abre `/baja?token=…`, entonces se eliminan todas las suscripciones de ese correo, en todos los barrios y en cualquier estado, y la respuesta es 200 con una página de baja confirmada. El token de baja no vence. Abrirlo otra vez, o cuando el correo ya no tiene suscripciones, da la misma página.

### Tokens

- **CA-01.10** Dado un token alterado, vencido (confirmación con más de 48 h), con el propósito equivocado (uno de baja en `/confirmar` o uno de confirmación en `/baja`), firmado con otra clave o ausente, cuando se abre `/confirmar` o `/baja`, entonces no cambia nada y la respuesta es 400 con una página que explica que el enlace no es válido.
- **CA-01.11** Dado un correo y unos barrios, cuando se firma un token de confirmación y luego se verifica con la misma clave, entonces se recuperan el propósito `confirmar`, el correo y los barrios. Lo mismo vale para un token de baja (propósito `baja` y correo, sin barrios). Esta prueba fija el formato que F03 usará para firmar.

### Clave de tokens

- **CA-01.12** Dado `APP_ENV=prod`, cuando arranca la app, entonces lee una sola vez, con descifrado, el parámetro de SSM que nombra `PARAM_CLAVE_TOKENS`. Si no puede leerlo, falla al arrancar con un error que nombra el parámetro. Dado `APP_ENV=local`, usa una clave fija de desarrollo definida en el código, y no llama a SSM. Esa clave no es un secreto, porque no firma nada en `prod`.

### Formulario (`GET /`)

- **CA-01.13** Dado el catálogo cargado, cuando se abre `GET /`, entonces la respuesta es 200 con HTML en español. El formulario tiene un campo de correo y una lista con todos los barrios del catálogo, agrupados por comuna y ordenados por nombre, sin campo de texto libre. Al enviarlo, la página llama a `POST /api/suscripciones` y muestra el `mensaje` de la respuesta. Todas las páginas llevan un pie que cita la fuente del catálogo (`datos/README.md`). **Verificación mixta:** el HTML se prueba de forma automática; que el JavaScript envíe el formulario y muestre el mensaje se verifica a mano en un navegador (F01-T10).
- **CA-01.14** Dado que el catálogo ya se leyó una vez en el proceso, cuando llegan más peticiones a `GET /` o a `POST /api/suscripciones`, entonces no se vuelve a consultar `avisacorte-barrios`. Esto protege la latencia p95 durante la prueba de carga (punto 4 del objetivo final).

### Errores en las páginas

- **CA-01.17** Dado que falla DynamoDB, cuando se abre `GET /`, `/confirmar` o `/baja`, entonces la respuesta es 503 con una página en español que pide intentar de nuevo, y se registra el error sin el correo completo ni el token.

### Catálogo

- **CA-01.16** (amplía CA-00.11 de F00) Dado un `barrios.csv` con una fila cuyo `nombre` o `comuna` está vacío, cuando se ejecuta el script de carga, entonces termina con error, indica la fila y no carga ningún barrio. El `datos/barrios.csv` del repositorio sigue pasando la validación.

### Logs

- **CA-01.15** En los flujos de suscripción, confirmación y baja, ningún log de la app contiene un correo completo ni un token. El correo aparece enmascarado: primera letra, `***` y el dominio (`a***@ejemplo.com`), igual que en la Lambda. Además, las páginas piden al navegador que no envíe el `Referer` (`<meta name="referrer" content="no-referrer">`), para que el token de la URL no salga hacia los enlaces externos.

## Reglas y validaciones

- Nombres del glosario y contratos de `specs/02-arquitectura.md` tal cual: tablas `avisacorte-barrios` y `avisacorte-suscripciones` (índice `por-email`), cola `avisacorte-avisos`, mensaje `confirmacion`, variable `PARAM_CLAVE_TOKENS`.
- El correo se normaliza (sin espacios alrededor, en minúsculas) antes de validar, guardar, encolar o firmar.
- Validación del correo: un formato razonable (`local@dominio.tld`) y como máximo 254 caracteres. No se consulta el DNS.
- Escrituras: una suscripción `confirmada` nunca se sobrescribe (escritura condicional). `GET /confirmar` solo actualiza suscripciones que ya existen y nunca las crea.
- Formato del token: `<carga>.<firma>`, ambos en base64url sin relleno.
  - La carga es JSON con `p` (propósito: `confirmar` o `baja`), `e` (correo normalizado), `b` (barrios, solo para confirmar) y `t` (emitido en segundos epoch, solo para confirmar).
  - La firma es HMAC-SHA256 de la carga con la clave de SSM, y se compara en tiempo constante.
  - Se usa solo la biblioteca estándar, porque la Lambda también firma tokens (F03) y no puede tener otras dependencias (CA-00.17).
- La carga del token no va cifrada: quien tiene el enlace ve el correo. Por eso el token no se registra en los logs (CA-01.15). Al planificar hay que revisar que el log de acceso de uvicorn no imprima la query string de `/confirmar` ni de `/baja`.
- `GET /baja` cambia datos con un GET porque la constitución pide "baja con un clic". Riesgo conocido: algunos filtros de correo corporativos abren los enlaces por su cuenta. Se acepta en el prototipo.
- Las páginas de éxito, de error y de baja usan Jinja2 y están en español.

## Dependencias

- Infraestructura:
  - En local, las tablas y la cola de `docker compose` (F00).
  - En AWS: tablas, cola y parámetro `SecureString` `/avisacorte/clave-tokens` (I03: CA-I03.3; tareas S2-04 y S3-04 de Carlos, pendientes). El rol de la tarea web necesita `ssm:GetParameter` y `kms:Decrypt` sobre ese parámetro (CA-I03.12).
- Catálogo: `datos/barrios.csv` (S1-08, hecho; 342 barrios y sectores).
- F03: envía el correo de confirmación (CA-03.3) y firma los tokens con el formato de CA-01.11. Hasta que F03 maneje `confirmacion`, en local ese mensaje termina en la DLQ (CA-00.13). Para probar de punta a punta en local, conviene implementar CA-03.3 justo después de F01.
- Dependencias nuevas que se decidirán en `/planificar`: `jinja2` (ya está en la constitución) y quizás `email-validator`. No cambian ningún invariante.
- Al planificar hay que actualizar `specs/02-arquitectura.md`:
  - el cuerpo JSON de `POST /api/suscripciones` y los códigos 422, 503, 400 y 404;
  - el formato del token;
  - la clave local de desarrollo;
  - la validación de `nombre` y `comuna` en el formato de `barrios.csv` (CA-01.16).
- Al planificar hay que resolver cómo comparten la app y la Lambda el módulo de tokens. Hoy el `Dockerfile` copia solo `app/`, y `lambda` no se puede importar como paquete.

## Decisiones (2026-12-06, Sam)

1. Se mantiene el límite de 5 barrios distintos por envío (CA-01.2).
2. En local la clave de tokens es una constante de desarrollo en el código, válida solo con `APP_ENV=local` (CA-01.12). No se agrega una variable de entorno.
3. (X-05) El cargador del catálogo rechaza filas con `nombre` o `comuna` vacíos (CA-01.16). Es una tarea pequeña dentro de F01.
4. Fuente del catálogo de barrios y comunas: Divipola de Planeación Municipal, hoja "Urbano" (S1-08, ver `datos/README.md`).
5. (2026-12-06, Sam, tras el primer `/verificar`) Se corrigen los hallazgos de `revisor-spec` (tareas F01-T13 a F01-T17):
   - El `Scan` del catálogo se autoriza con el ADR-0006 (pendiente del visto bueno de Carlos).
   - La parte de JavaScript de CA-01.13 se verifica a mano (F01-T10). El pie que cita la fuente pasa a ser parte de CA-01.13.
   - Nuevo CA-01.17: 503 con una página en español si falla DynamoDB en las páginas.
   - CA-01.15 incluye `no-referrer`.
   - Se precisa el contrato de tokens: `t` entero, clave tal cual sin decodificar, forma de los enlaces. También se ajustan I03 (clave en base64, `APP_ENV=prod` explícito) y las referencias en F00, F02 y F03.

## Preguntas abiertas

Ninguna.
