# F03 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F03-T01** · Sam · CA-03.13 · Pruebas de interoperabilidad: firmar con `notificador.tokens` y verificar con `app.tokens` y al revés, para `confirmar` y `baja`; otra clave no se acepta. Luego `lambda/notificador/tokens.py` (cierra X-09 junto con F03-T04). La comparación de `CLAVE_LOCAL` pasa a F03-T04, donde la Lambda la define
- [x] **F03-T02** · Sam · CA-03.9 · Pruebas de la copia de fechas con los ejemplos de `tests/test_fechas.py`, comparación con `app.fechas.para_mostrar` y `dia_para_asunto` (también el 31 de diciembre a las 20:00 de Colombia, que en UTC es otro año). Luego `lambda/notificador/fechas.py`
- [x] **F03-T03** · Sam · CA-03.3, CA-03.9 · Pruebas de los textos: asunto y cuerpo de confirmación, aviso, recordatorio y cancelación; `lugar` con 1, 2 y 5 barrios; "energía"; con y sin fuente. Luego `lambda/notificador/textos.py` y la dataclass `Corte` de `datos.py` (adelantada de F03-T05)
- [x] **F03-T04** · Sam · CA-03.12, CA-03.14, CA-03.15 · Pruebas de `desde_entorno` (SSM una sola vez en `prod`, error que nombra la variable que falta, clave fija y sin SSM en local, igual a `CLAVE_LOCAL` de `app/clave.py`, `CorreoSES` en `prod`, `CORREOS_POR_SEGUNDO` inválido) y de `Ritmo` con reloj falso. Luego `lambda/notificador/dependencias.py` y `Ritmo` en `correo.py`. La lectura de SSM una sola vez entre varias invocaciones se prueba en F03-T06, donde el `handler` guarda las `Dependencias`
- [x] **F03-T05** · Sam · CA-03.4, CA-03.6 · Pruebas con moto de `obtener_corte`, `nombres_de_barrios` (orden, barrio que falta, más de 100) y `confirmados` (solo `confirmada`, paginado). Luego `lambda/notificador/datos.py`
- [ ] **F03-T06** · Sam · CA-03.1, CA-03.2, CA-03.15, CA-03.16 · Pruebas del `handler`: JSON inválido, `version` distinta de 1, `tipo` desconocido, fallos de AWS con la operación en el log, sin el cuerpo; `Dependencias` armadas en la primera invocación. Luego `handler.py` con la nueva firma de `MANEJADORES`, y ajuste de las pruebas de CA-00.13 y CA-00.15 que usaban `aviso` como tipo sin manejador
- [ ] **F03-T07** · Sam · CA-03.2, CA-03.3, CA-03.16 · Pruebas del manejador `confirmacion` (campos, correo enviado, token que acepta la app, log enmascarado). Luego `confirmacion` en `manejadores.py`
- [ ] **F03-T08** · Sam · CA-03.2, CA-03.4 a CA-03.8, CA-03.16 · Pruebas del fan-out: destinatarios sin repetidos, lotes de 10, corte cancelado o programado según el tipo, sin suscriptores, corte inexistente, `Failed` en `SendMessageBatch` y error de DynamoDB, línea de log. Luego `fan_out`
- [ ] **F03-T09** · Sam · CA-03.2, CA-03.7, CA-03.9 a CA-03.12, CA-03.16 · Pruebas del manejador `correo`: contenido y remitente en moto SES, enlace de baja que acepta la app, corte cancelado sin envío, SES que rechaza uno del lote, espera entre envíos, línea de log. Luego `correo`
- [ ] **F03-T10** · Sam · CA-03.17 · `notificador-local` con `Dependencias`, variables de `docker-compose.yml` (`URL_PUBLICA`, `CORREOS_POR_SEGUNDO`, `depends_on` de `inicializar`) y verificación manual de punta a punta en `docker compose` y en un navegador. Anotar el procedimiento en `README.md` y el resultado aquí

- [ ] **F03-T11** · Carlos · (infra) · Lambda `avisacorte-notificador` (Python 3.12, 128 MB, timeout de 30 segundos, concurrencia reservada 1) mapeada a la cola con lotes de 10 y `ReportBatchItemFailures`; visibilidad de la cola de al menos 180 segundos y DLQ con 3 recepciones; variables `APP_ENV=prod`, `REMITENTE`, `URL_PUBLICA`, `PARAM_CLAVE_TOKENS`, `CORREOS_POR_SEGUNDO=1`, `COLA_AVISOS_URL` y las tablas → I03 (CA-I03.5, CA-I03.6, con el timeout como ajuste propuesto), tarea S3-04
- [ ] **F03-T12** · Carlos · (infra) · Rol de la Lambda: `dynamodb:GetItem` y `BatchGetItem` en `avisacorte-cortes` y `avisacorte-barrios`; `dynamodb:Query` en `avisacorte-suscripciones`; `sqs:SendMessage`, `ReceiveMessage`, `DeleteMessage` y `GetQueueAttributes` en la cola; `ses:SendEmail` sobre la identidad; `ssm:GetParameter` y `kms:Decrypt` sobre el parámetro; logs → I03 (CA-I03.12, con los permisos como ajuste propuesto), tarea S3-04
- [ ] **F03-T13** · Carlos · (infra) · Identidad de SES verificada con DKIM y buzones de Sam, Carlos y el profesor verificados mientras siga el sandbox → I02 (CA-I02.1, CA-I02.3), tarea S1-05
- [ ] **F03-T14** · Sam y Carlos · CA-03.18 · Verificación en AWS: confirmación en un buzón verificado, aviso en menos de 2 minutos y recordatorio con `HORAS_RECORDATORIO=1`. Parte de S4-05

Bloqueos:

- F03-T14 espera F03-T11 a F03-T13, las tablas y el parámetro (S2-04), el empaquetado de la Lambda (S4-03, X-07) y el servicio web en AWS (S4-01).
- F03-T11 y F03-T12 dependen de que Carlos acepte los ajustes propuestos a CA-I03.6 y CA-I03.12.
- Las tareas de código F03-T01 a F03-T10 no tienen bloqueos: se prueban con moto y en `docker compose`.
