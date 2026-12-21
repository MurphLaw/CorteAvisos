# F03 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F03-T01** · Sam · CA-03.13 · Pruebas de interoperabilidad: firmar con `notificador.tokens` y verificar con `app.tokens` y al revés, para `confirmar` y `baja`; otra clave no se acepta. Luego `lambda/notificador/tokens.py` (cierra X-09 junto con F03-T04). La comparación de `CLAVE_LOCAL` pasa a F03-T04, donde la Lambda la define
- [x] **F03-T02** · Sam · CA-03.9 · Pruebas de la copia de fechas con los ejemplos de `tests/test_fechas.py`, comparación con `app.fechas.para_mostrar` y `dia_para_asunto` (también el 31 de diciembre a las 20:00 de Colombia, que en UTC es otro año). Luego `lambda/notificador/fechas.py`
- [x] **F03-T03** · Sam · CA-03.3, CA-03.9 · Pruebas de los textos: asunto y cuerpo de confirmación, aviso, recordatorio y cancelación; `lugar` con 1, 2 y 5 barrios; "energía"; con y sin fuente. Luego `lambda/notificador/textos.py` y la dataclass `Corte` de `datos.py` (adelantada de F03-T05)
- [x] **F03-T04** · Sam · CA-03.12, CA-03.14, CA-03.15 · Pruebas de `desde_entorno` (SSM una sola vez en `prod`, error que nombra la variable que falta, clave fija y sin SSM en local, igual a `CLAVE_LOCAL` de `app/clave.py`, `CorreoSES` en `prod`, `CORREOS_POR_SEGUNDO` inválido) y de `Ritmo` con reloj falso. Luego `lambda/notificador/dependencias.py` y `Ritmo` en `correo.py`. La lectura de SSM una sola vez entre varias invocaciones se prueba en F03-T06, donde el `handler` guarda las `Dependencias`
- [x] **F03-T05** · Sam · CA-03.4, CA-03.6 · Pruebas con moto de `obtener_corte`, `nombres_de_barrios` (orden, barrio que falta, más de 100) y `confirmados` (solo `confirmada`, paginado). Luego `lambda/notificador/datos.py`
- [x] **F03-T06** · Sam · CA-03.1, CA-03.2, CA-03.15, CA-03.16 · Pruebas del `handler`: JSON inválido, `version` distinta de 1, `tipo` desconocido, fallos de AWS con la operación en el log, sin el cuerpo; `Dependencias` armadas en la primera invocación. Luego `handler.py` con la nueva firma de `MANEJADORES`, y ajuste de las pruebas de CA-00.13 y CA-00.15 que usaban `aviso` como tipo sin manejador. Se adelantó de F03-T10 que `preparar()` de `notificador-local` deje `handler.DEPENDENCIAS`, porque `handler.CORREO` ya no existe; `MensajeInvalido` vive en `manejadores.py`
- [x] **F03-T07** · Sam · CA-03.2, CA-03.3, CA-03.16 · Pruebas del manejador `confirmacion` (campos, correo enviado, token que acepta la app, log enmascarado). Luego `confirmacion` en `manejadores.py`
- [x] **F03-T08** · Sam · CA-03.2, CA-03.4 a CA-03.8, CA-03.16 · Pruebas del fan-out: destinatarios sin repetidos, lotes de 10, corte cancelado o programado según el tipo, sin suscriptores, corte inexistente, `Failed` en `SendMessageBatch` y error de DynamoDB, línea de log. Luego `fan_out`
- [x] **F03-T09** · Sam · CA-03.2, CA-03.7, CA-03.9 a CA-03.12, CA-03.16 · Pruebas del manejador `correo`: contenido y remitente en moto SES, enlace de baja que acepta la app, corte cancelado sin envío, SES que rechaza uno del lote, espera entre envíos, línea de log. Luego `correo`
- [x] **F03-T10** · Sam · CA-03.17 · `notificador-local` con `Dependencias` (hecho en F03-T06), variables de `docker-compose.yml` (`URL_PUBLICA`, `CORREOS_POR_SEGUNDO`, `depends_on` de `inicializar`) y verificación manual de punta a punta en `docker compose` y en un navegador. Anotar el procedimiento en `README.md` y el resultado aquí. Hecho: compose, README y recorrido con `curl` (abajo). Falta el recorrido con clics en un navegador real. Decisión de Sam (2026-12-20): ese recorrido se hace en AWS después del despliegue, junto con F03-T14, y no en local

- [x] **F03-T11** · Carlos · (infra) · Lambda `avisacorte-notificador` (Python 3.12, 128 MB, timeout de 30 segundos, concurrencia reservada 1) mapeada a la cola con lotes de 10 y `ReportBatchItemFailures`; visibilidad de la cola de al menos 180 segundos y DLQ con 3 recepciones; variables `APP_ENV=prod`, `REMITENTE`, `URL_PUBLICA`, `PARAM_CLAVE_TOKENS`, `CORREOS_POR_SEGUNDO=1`, `COLA_AVISOS_URL` y las tablas → I03 (CA-I03.5, CA-I03.6, con el timeout como ajuste propuesto), tarea S3-04. Pasos de consola: `infra/consola/F03-T11-lambda-notificador.md`; necesita antes el rol de F03-T12. Hecha por Carlos el 2026-12-20 con el plan B de concurrencia (paso 4.9 de la guía): la cuenta no deja reservar concurrencia, así que el disparador tiene máximo 2 y `CORREOS_POR_SEGUNDO=0.5`
- [x] **F03-T12** · Carlos · (infra) · Rol `avisacorte-notificador` de la Lambda, en la ruta `/avisacorte/` y con el límite `avisacorte-limite-permisos` (la consola de IAM no deja elegir la ruta: se crea desde CloudShell): `dynamodb:GetItem` y `BatchGetItem` en `avisacorte-cortes` y `avisacorte-barrios`; `dynamodb:Query` en `avisacorte-suscripciones`; `sqs:SendMessage`, `ReceiveMessage`, `DeleteMessage` y `GetQueueAttributes` en la cola; `ses:SendEmail` sobre la identidad; `ssm:GetParameter` y `kms:Decrypt` sobre el parámetro; logs → I03 (CA-I03.12, con los permisos como ajuste propuesto), tarea S3-04. Pasos: `infra/consola/F03-T12-rol-notificador.md`; políticas en `infra/iam/politicas/avisacorte-notificador-*.json`. Va antes de F03-T11
- [x] **F03-T13** · Carlos · (infra) · Identidad de SES verificada con DKIM y buzones de Sam, Carlos y el profesor verificados, porque la demo corre en el sandbox → I02 (CA-I02.1, CA-I02.3), tarea S1-05. Hecha el 2026-12-20, después de X-14. Pasos (también DMARC y, opcional, la salida del sandbox): `infra/consola/F03-T13-ses.md`
- [x] **F03-T14** · Sam y Carlos · CA-03.18 · Verificación en AWS: confirmación en un buzón verificado, aviso en menos de 2 minutos y recordatorio, con `HORAS_RECORDATORIO=1` o con un corte a 12 horas y unos minutos (CA-03.18). Parte de S4-05. **Resultado (2026-12-20, Sam), con el flujo normal en `https://cortes.femride-demo.com`:**
  - suscripción con un buzón verificado; llegó la confirmación y se confirmó;
  - en `/admin`, un corte para el 2026-12-21 a las 06:00;
  - el aviso llegó en menos de 2 minutos.

  El recordatorio se prueba con `HORAS_RECORDATORIO` en 12, sin cambiar la variable (CA-03.18): ese corte lo programa para el 2026-12-20 a las 18:00, hora de Colombia, si se registró antes de esa hora. Sam cierra F03 con esta evidencia. Si el recordatorio no llega, F03 vuelve a "Aprobada"

Bloqueos:

- Ninguno: F03-T11 a F03-T13, S2-04, S4-01 y S4-03 están cerradas (2026-12-20).

Verificación manual de F03-T10 (2026-12-13, Docker 29.7.2, catálogo real, procedimiento en `README.md`), con `curl` y los enlaces que trae cada correo:

1. `POST /api/suscripciones` de `prueba@avisacorte.example` a San Fernando Viejo y El Ingenio → 202. `notificador-local` escribió el correo "Confirma tu suscripción a AvisaCorte" con los dos nombres, el enlace `http://localhost:8080/confirmar?token=…` y la línea `Correo confirmacion enviado a p***@avisacorte.example` (CA-03.3).
2. El enlace del correo → 200 "Suscripción confirmada" con los dos barrios.
3. Corte de agua en San Fernando Viejo y Alameda, del 17 de diciembre de 8:00 a 14:00, con fuente → 303. En menos de un segundo: `Fan-out de aviso del corte <id>: 1 destinatarios` y el correo "Corte de agua en San Fernando Viejo y Alameda el 17 de diciembre", con el horario en hora de Colombia, la descripción, la fuente y el enlace de baja (CA-03.4, CA-03.9).
4. `recordatorio` encolado a mano → correo "Recordatorio: corte de agua en …".
5. Cancelación desde `/admin` → 303 y correo "Cancelado: corte de agua en …".
6. `aviso` tardío del corte cancelado → `Sin correos de aviso del corte <id>: el corte está cancelado`, ningún correo (CA-03.5).
7. Enlace de baja del aviso → 200 "Te diste de baja"; `por-email` queda sin suscripciones.
8. `{"version": 2, "tipo": "aviso"}` → `inválido: version distinta de 1` tres veces, a 30 s, y el mensaje quedó en `avisacorte-avisos-dlq` (CA-03.1).
9. Ni el log de la app ni el de `notificador-local` tienen el correo completo.

El recorrido con clics en un navegador se hizo en AWS junto con F03-T14 (decisión de Sam). Menor: el log dice "1 destinatarios" con un solo destinatario.
