# F01 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F01-T01** · Sam · CA-01.16 · Pruebas del cargador con `nombre` o `comuna` vacíos; luego la validación en `scripts/local/inicializar.py` y la nota en `datos/README.md`
- [x] **F01-T02** · Sam · CA-01.10, CA-01.11 · Pruebas de `app/tokens.py`: ida y vuelta, alterado, vencido, propósito cruzado, otra clave y malformado; luego el módulo
- [x] **F01-T03** · Sam · CA-01.12 · Pruebas de la clave (local sin SSM, `prod` con moto `ssm`, `prod` sin parámetro); luego `app/clave.py`, su conexión en `create_app()`, el extra `ssm` de moto y el ajuste de las pruebas de `prod` existentes
- [x] **F01-T04** · Sam · CA-01.14 · Pruebas del catálogo (una sola lectura, paginación, orden por comuna y por nombre); luego `app/catalogo.py` y su conexión en `create_app()`
- [x] **F01-T05** · Sam · CA-01.4, CA-01.5, CA-01.7, CA-01.8, CA-01.9 · Pruebas del repositorio con moto (normalizar, guardar sin tocar las `confirmada`, confirmar solo las que existen, baja por el índice `por-email`); luego `app/suscripciones.py` y `app/cola.py`
- [x] **F01-T06** · Sam · CA-01.1, CA-01.2, CA-01.3, CA-01.4, CA-01.5, CA-01.6 · Pruebas de `POST /api/suscripciones`; luego `app/rutas/suscripciones.py` y el manejador de 422 en español en `create_app()`
- [x] **F01-T07** · Sam · CA-01.7, CA-01.8, CA-01.9, CA-01.10 · Pruebas de `GET /confirmar` y `GET /baja`; luego `app/rutas/paginas.py`, `jinja2` y las plantillas de resultado
- [x] **F01-T08** · Sam · CA-01.13 · Prueba de `GET /`; luego `inicio.html` (casillas por comuna y `fetch`) y `base.html` con el pie que cita la fuente del catálogo
- [x] **F01-T09** · Sam · CA-01.15 · Pruebas de `enmascarar`, de `FiltroTokens` y de los flujos sin correo completo ni token en los logs; luego `app/logs.py` (`configurar_logs()` pasa allí desde `main.py`)
- [x] **F01-T10** · Sam · CA-01.1, CA-01.7, CA-01.9, CA-01.13 (JavaScript) · Verificación manual en `docker compose`: suscribirse desde el navegador, ver el mensaje `confirmacion` en `notificador-local` (irá a la DLQ hasta F03) y la suscripción `pendiente`, y abrir `/confirmar` y `/baja` con tokens firmados a mano con la clave local. Anotar el procedimiento en `README.md` y el resultado aquí. Resultado (Sam, 2026-12-20, `docker compose` y navegador): todo bien. Página por comunas y sin texto libre; el JavaScript muestra el error de más de 5 barrios y de ningún barrio sin recargar, y "Revisa tu correo" al suscribirse; dos suscripciones `pendiente` y el correo en `notificador-local`; el enlace confirma (`confirmada`, también al recargar); el enlace de baja de un aviso deja la tabla vacía y repite la página; logs con el correo enmascarado y `token=***`

Correcciones tras el primer `/verificar` (decisión 5 de la spec):

- [x] **F01-T13** · Sam · CA-01.14 · ADR-0006, que autoriza el `Scan` del catálogo (falta el visto bueno de Carlos, X-11); excepción anotada en ADR-0002, en `02-arquitectura.md` y en la checklist de `/verificar`
- [x] **F01-T14** · Sam · CA-01.11 · Contrato de tokens: `t` entero, clave tal cual sin decodificar, forma de los enlaces y lectura también desde la Lambda. I03: clave en base64 y `APP_ENV=prod` explícito. Referencias corregidas en F00, F02, F03 y `lambda/notificador/correo.py`
- [x] **F01-T15** · Sam · CA-01.17 · Pruebas de 503 en `GET /`, `/confirmar` y `/baja`; luego el manejador de errores de AWS, la plantilla y `app/rutas/errores.py` (solo el código del error en el log)
- [x] **F01-T16** · Sam · CA-01.15, CA-01.2, CA-01.13 · `no-referrer` en `base.html`; el motivo del 422 recorta los `barrio_id` largos; la portada toma las horas de `HORAS_RECORDATORIO`
- [x] **F01-T17** · Sam · CA-01.6, CA-01.16, CA-01.13 · Trazabilidad: la prueba del 503 por DynamoDB revisa el log; prueba de CA-01.16 sobre el catálogo real; el pie pasa a ser parte de CA-01.13
- [x] **F01-T18** · Sam · CA-01.17, CA-01.6, CA-01.10 · Correcciones del segundo `/verificar`:
  - el 503 en HTML queda solo en `GET /`, `/confirmar` y `/baja`, sin manejador global;
  - el log nombra la operación de AWS que falló;
  - pruebas de `BotoCoreError` y de `t` con decimales, booleano o fuera de rango (que ahora da 400);
  - trazabilidad del plan y del roadmap, y "(pendiente X-11)" donde se cita el ADR-0006.

- [x] **F01-T11** · Carlos · (infra) · Tablas y parámetro `SecureString` `/avisacorte/clave-tokens` → I03 (CA-I03.2, CA-I03.3), tarea S2-04
- [x] **F01-T12** · Carlos · (infra) · Rol de la tarea web con `ssm:GetParameter` y `kms:Decrypt` sobre el parámetro, y escritura en `avisacorte-suscripciones` y en la cola → I03 (CA-I03.12), tarea S4-01. Pasos: `infra/consola/S4-01-a-roles-web.md`

Verificación manual de F01-T10 (2026-12-06, Docker 29.7.2, catálogo real, procedimiento en `README.md`):

1. `inicializar` cargó 342 barrios; `GET /health` 200.
2. `GET /` 200 en HTML con 342 casillas en las comunas 1 a 22, en orden, y el pie con la fuente. El JavaScript del formulario pasa `node --check`.
3. `POST /api/suscripciones` con `" Prueba@AvisaCorte.example "` y dos barrios → 202 "Revisa tu correo". Quedaron dos pares `pendiente` con el correo normalizado y `creado_en` en UTC (`2026-12-07T02:06:42Z`). Un barrio inexistente → 422 que lo nombra.
4. `notificador-local` recibió el `confirmacion` ("tipo sin manejador" hasta F03).
5. `/confirmar` con un token firmado con la clave local → 200 "Suscripción confirmada" con San Fernando Viejo y El Ingenio, y ambos pares `confirmada`. El token alterado → 400.
6. `/baja` → 200 "Te diste de baja" y la tabla vacía; repetida → 200; `/confirmar` después de la baja → 404, sin recrear nada.
7. El log de la app muestra `p***@avisacorte.example` y `token=***`. El correo completo y los tokens aparecen 0 veces.

Pendiente de Sam: el paso 2 del procedimiento en un navegador real (clic en "Suscribirme"). Aquí se probó con `curl`, con el mismo JSON que envía el `fetch`, porque la sesión no tenía navegador.

Bloqueos:

- Ninguno para implementar F01-T01 a F01-T10: todo corre con moto y `docker compose`.
- El despliegue en AWS depende de F01-T11, F01-T12 y S3-04 (la cola), todas pendientes.
- La confirmación de punta a punta (llega el correo y se hace clic) depende de F03 (CA-03.3) y de que la Lambda firme con el mismo formato (X-09).
- En la demo, el formulario necesita el catálogo cargado en la tabla real (X-10).
