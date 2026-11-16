# ADR-0003 · Correos con SES a través de una cola y una Lambda

Estado: Aceptada · Fecha: 2026-11-16 · Decide: Sam, Carlos

## Contexto

Un aviso puede tener muchos destinatarios. SES limita el ritmo de envío (1 por segundo en sandbox). La web debe responder rápido aunque se publique un corte grande.

## Decisión

La web solo encola. La Lambda `notificador` hace el fan-out en dos pasos (evento → un mensaje por destinatario) y es la única que llama a SES, con remitente del subdominio propio y firma DKIM.

## Alternativas descartadas

- SNS con suscripciones por correo: obliga a la confirmación genérica de AWS y no permite diseño ni remitente propio.
- Enviar desde la web: bloquea peticiones y mezcla responsabilidades.

## Consecuencias

- Reintentos y DLQ por destinatario, sin reenviar a todos ante un fallo.
- SQS estándar entrega "al menos una vez": puede haber un correo repetido ocasional (aceptado para el prototipo).
