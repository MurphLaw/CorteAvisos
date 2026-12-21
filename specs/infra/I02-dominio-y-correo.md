# I02 · Dominio, certificado y correo

Estado: Borrador · Responsable: Carlos · Semanas 1 y 3

## Para qué sirve

Publica la app en `cortes.femride-demo.com` con HTTPS y permite enviar correos firmados desde `avisos@cortes.femride-demo.com`. La demo funciona dentro del sandbox de SES, enviando solo a destinatarios verificados; pedir la salida del sandbox es opcional (decisión 1).

## Criterios de aceptación

- **CA-I02.1** La identidad de dominio `cortes.femride-demo.com` está verificada en SES (`us-east-1`), con DKIM activado mediante los 3 registros CNAME creados en Route 53.
- **CA-I02.2** Existe el registro TXT `_dmarc.cortes.femride-demo.com` con `v=DMARC1; p=none`.
- **CA-I02.3** Los correos de Sam, Carlos y del profesor están verificados como destinatarios en SES, porque la demo corre dentro del sandbox, que solo envía a direcciones verificadas. Pedir la salida del sandbox es opcional; si se pide, va con la descripción del caso de uso (avisos transaccionales con doble confirmación y baja con un clic).
- **CA-I02.4** Existe un certificado público de ACM en `us-east-1` para `cortes.femride-demo.com`, validado por DNS en Route 53.
- **CA-I02.5** En la semana 4, `cortes.femride-demo.com` es un registro alias A que apunta al ALB.
- **CA-I02.6** Ningún registro del dominio raíz ni de otros subdominios se modificó.

## Notas para Carlos

- SES: identidad de dominio en lugar de dirección individual, porque permite cualquier remitente del subdominio y la firma DKIM mejora la entrega.
- ACM: el certificado debe estar en la misma región que el ALB (`us-east-1`). La consola ofrece crear los registros en Route 53 con un botón.
- Alias A en Route 53 en lugar de CNAME, porque las consultas a un alias del ALB no se cobran.
- En el sandbox, una suscripción con un correo no verificado responde "Revisa tu correo", pero SES rechaza el envío y el mensaje termina en la DLQ al tercer intento. Eso dispara las alarmas de DLQ y de errores de la Lambda (CA-I05.2). En la demo, suscribirse solo con los correos verificados y vaciar la DLQ antes de presentar.

## Estado (2026-12-20)

- Cumplidos: CA-I02.4 (certificado emitido y válido) y CA-I02.5 (alias A al ALB), comprobados con `curl`.
- Cumplidos: CA-I02.1, CA-I02.2 y CA-I02.3. SES se rehízo con `femride` (X-14), y la confirmación llega a un buzón verificado (F03-T14). El DMARC responde en el DNS público.
- Sin revisar: CA-I02.6.

## Decisiones

1. **Sandbox (Sam, 2026-12-20; falta la aprobación de Carlos).** La salida del sandbox deja de ser obligatoria: los cinco criterios de éxito de la demo (`specs/01-producto.md`) se cumplen con destinatarios verificados, la prueba de carga no envía correos y AWS podría no responder antes de la presentación. Si se pide y AWS la aprueba, subir `CORREOS_POR_SEGUNDO`, la concurrencia de la Lambda o reducir el permiso de SES del rol siguen siendo cambios de spec.
