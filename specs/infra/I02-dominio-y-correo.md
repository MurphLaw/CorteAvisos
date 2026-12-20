# I02 · Dominio, certificado y correo

Estado: Borrador · Responsable: Carlos · Semanas 1 y 3

## Para qué sirve

Publica la app en `cortes.femride-demo.com` con HTTPS y permite enviar correos firmados desde `avisos@cortes.femride-demo.com`. La salida del sandbox de SES puede tardar o ser rechazada, por eso se pide en la semana 1.

## Criterios de aceptación

- **CA-I02.1** La identidad de dominio `cortes.femride-demo.com` está verificada en SES (`us-east-1`), con DKIM activado mediante los 3 registros CNAME creados en Route 53.
- **CA-I02.2** Existe el registro TXT `_dmarc.cortes.femride-demo.com` con `v=DMARC1; p=none`.
- **CA-I02.3** La solicitud de salida del sandbox de SES está enviada en la semana 1, con descripción del caso de uso (avisos transaccionales con doble confirmación y baja con un clic). Mientras se aprueba, los correos de Sam, Carlos y del profesor están verificados como destinatarios.
- **CA-I02.4** Existe un certificado público de ACM en `us-east-1` para `cortes.femride-demo.com`, validado por DNS en Route 53.
- **CA-I02.5** En la semana 4, `cortes.femride-demo.com` es un registro alias A que apunta al ALB.
- **CA-I02.6** Ningún registro del dominio raíz ni de otros subdominios se modificó.

## Notas para Carlos

- SES: identidad de dominio en lugar de dirección individual, porque permite cualquier remitente del subdominio y la firma DKIM mejora la entrega.
- ACM: el certificado debe estar en la misma región que el ALB (`us-east-1`). La consola ofrece crear los registros en Route 53 con un botón.
- Alias A en Route 53 en lugar de CNAME, porque las consultas a un alias del ALB no se cobran.
