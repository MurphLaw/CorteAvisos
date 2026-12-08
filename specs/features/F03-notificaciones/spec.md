# F03 · Notificaciones (Lambda notificador)

Estado: Borrador · Responsable: Sam · Historias: HU-02, HU-07, HU-08, HU-09

## Para qué sirve

Es el único componente que envía correos. Convierte cada evento de la cola en correos individuales y los envía con SES sin bloquear la web, incluso si un aviso tiene miles de destinatarios. Cubre los puntos 1, 2 y 3 del objetivo final.

## Alcance

- Dentro: Lambda `avisacorte-notificador` disparada por la cola `avisacorte-avisos`; mensajes `confirmacion`, `aviso`, `recordatorio`, `cancelacion` y `correo`; plantillas de correo en español.
- Fuera: SMS, push, seguimiento de aperturas, idempotencia estricta (mejora futura).

## Criterios de aceptación

- **CA-03.1** Dado un mensaje `aviso`, `recordatorio` o `cancelacion`, cuando la Lambda lo procesa, entonces consulta los suscriptores `confirmada` de cada barrio del corte, elimina correos repetidos y encola un mensaje `correo` por destinatario, en lotes de hasta 10.
- **CA-03.2** Dado un mensaje `correo`, cuando la Lambda lo procesa, entonces envía con SES desde `REMITENTE` un correo que incluye el servicio, los barrios, el horario en hora de Colombia, el enlace a la fuente si existe y un enlace de baja firmado.
- **CA-03.3** Dado un mensaje `confirmacion`, cuando se procesa, entonces se envía el correo con el enlace `/confirmar?token=…`, válido por 48 h.
- **CA-03.4** Dado un `recordatorio` de un corte `cancelado`, cuando se procesa, entonces no se encola ningún correo.
- **CA-03.5** Dado que SES rechaza un envío, cuando se procesa el mensaje, entonces la Lambda reporta ese mensaje como fallido (respuesta parcial del lote) para que SQS lo reintente, sin reenviar los demás mensajes del lote.
- **CA-03.6** Dado un mensaje con `version` desconocida o un `tipo` inválido, cuando se procesa, entonces se registra un error y el mensaje se descarta sin reintentos infinitos (termina en la DLQ).
- **CA-03.7** Un barrio sin suscriptores confirmados no produce mensajes `correo` ni errores.

## Reglas y validaciones

- La concurrencia reservada de la Lambda se configura en infraestructura para no superar la cuota de envío de SES (1 por segundo en sandbox).
- Asunto de los correos: "Corte de agua en San Fernando el 3 de diciembre", "Recordatorio: …", "Cancelado: …".
- Los enlaces de confirmación y de baja usan el formato de tokens de F01 (CA-01.11) y la sección "Tokens de confirmación y baja" de `specs/02-arquitectura.md`. La Lambda tiene su propia copia del módulo de tokens, con una prueba de interoperabilidad con `app/tokens.py` (X-09).

## Dependencias

- Infraestructura: Lambda con mapeo a la cola, `ReportBatchItemFailures` activado, DLQ con 3 recepciones máximas, identidad de SES verificada, parámetro de SSM (I02, I03).
- F01 y F02 producen los mensajes.

## Preguntas abiertas

- [NECESITA ACLARACIÓN] ¿Correo en HTML y texto plano, o solo texto plano para la demo?
- [PROPUESTA desde F02, primer `/verificar`] Ampliar CA-03.4: un `aviso` o un `recordatorio` de un corte `cancelado` no encola correos. Cubre la carrera entre editar y cancelar de F02, en la que puede llegar un `aviso` después de la `cancelacion`.
