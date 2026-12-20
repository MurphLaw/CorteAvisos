# F03-T13 y S1-05 · Correo con SES: dominio, DKIM, DMARC y destinatarios verificados

Para: Carlos · Spec: `specs/infra/I02-dominio-y-correo.md` (CA-I02.1, CA-I02.2, CA-I02.3, CA-I02.6) · Tareas: F03-T13 y S1-05 · Tiempo estimado: 40 minutos de trabajo, más la espera de la respuesta de AWS (normalmente 24 horas)

**Lo necesario para la demo son las secciones 1 a 3**: la identidad del dominio, el DMARC y los destinatarios verificados. La demo corre dentro del sandbox de SES (CA-I02.3). La sección 4, pedir la salida del sandbox, es **opcional**: hazla solo si Sam y tú lo deciden.

## Para qué sirve

- **SES** (Simple Email Service) es el servicio que envía los correos de AvisaCorte: confirmación, aviso, recordatorio y cancelación. Solo la Lambda `avisacorte-notificador` lo usa.
- **Identidad de dominio**: le demuestra a SES que el proyecto controla `cortes.femride-demo.com`, y así puede enviar desde cualquier dirección del subdominio, como `avisos@cortes.femride-demo.com`.
- **DKIM**: SES firma cada correo, y los buzones (Gmail, Outlook) comprueban la firma con 3 registros DNS. Sin firma, los correos suelen ir a spam.
- **DMARC**: un registro DNS que les dice a los buzones qué hacer con correos que dicen venir del subdominio y no pasan la firma. Con `p=none` solo observan; no bloquean nada.
- **Sandbox**: toda cuenta nueva empieza ahí. En sandbox solo se puede enviar a direcciones verificadas, hasta 200 correos al día y 1 por segundo. Por eso la Lambda usa `CORREOS_POR_SEGUNDO=1`.

SES cobra USD 0,10 por cada 1000 correos. Para la demo es menos de un centavo, y no cobra por hora.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**. La identidad debe estar en la misma región que la Lambda.
2. La zona `femride-demo.com` ya existe en Route 53. Tus barandas te dejan crear registros **solo** bajo `cortes.femride-demo.com` (CA-I01.6). Todos los registros de esta guía están ahí.
3. Ten a mano los correos de Sam, el tuyo y el del profesor. Cada uno recibirá un enlace de verificación que hay que abrir en menos de 24 horas.

El subdominio del proyecto es `cortes.femride-demo.com` (decidido en X-02).

## 1. Identidad de dominio con DKIM (CA-I02.1)

1. Abre **Amazon SES → Configuration → Identities → Create identity**.
2. Identity type: **Domain**. Domain: `cortes.femride-demo.com`.
3. **No** marques "Use a custom MAIL FROM domain": no hace falta para la demo y pide un registro MX.
4. Verifying your domain → Advanced DKIM settings:
   - Identity type: **Easy DKIM**;
   - DKIM signing key length: **RSA_2048_BIT**;
   - **Publish DNS records to Route53**: marcado. SES crea los 3 registros CNAME en la zona por ti.
   - DKIM signatures: **Enabled**.
5. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
6. **Create identity**.
7. En la identidad, pestaña **Authentication**, la columna *DKIM configuration* pasa de *Pending* a **Successful**, y la identidad queda **Verified**. Suele tardar minutos; AWS dice que hasta 72 horas.

Si la casilla de Route 53 falla por permisos, crea a mano los 3 CNAME que muestra SES en **Route 53 → Hosted zones → femride-demo.com → Create record**. Sus nombres terminan en `._domainkey.cortes.femride-demo.com`.

## 2. Registro DMARC (CA-I02.2)

1. Abre **Route 53 → Hosted zones → femride-demo.com → Create record**.
2. Record name: `_dmarc.cortes` (la consola completa el resto: `_dmarc.cortes.femride-demo.com`).
3. Record type: **TXT**. Value, con las comillas:

   ```text
   "v=DMARC1; p=none"
   ```

4. TTL: 300. **Create records**.

## 3. Destinatarios verificados (CA-I02.3)

Repite por cada correo (Sam, tú y el profesor):

1. **SES → Identities → Create identity**.
2. Identity type: **Email address**. Email address: el correo.
3. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
4. **Create identity**. SES envía un correo con un enlace. Hay que abrirlo en menos de 24 horas: avísales a Sam y al profesor.

Cuando todos abran su enlace, las tres identidades quedan **Verified**. Para la demo, la persona que se suscriba en vivo debe usar una de estas direcciones. Si usa otra, SES rechaza el envío, el mensaje termina en la DLQ y saltan las alarmas de DLQ y de errores de la Lambda (CA-I05.2). Antes de presentar, revisa que la DLQ esté vacía.

## 4. Opcional: solicitar la salida del sandbox

Solo si Sam y tú deciden pedirla. Sin ella, la demo funciona igual con los destinatarios de la sección 3. Con ella, cualquier persona podría suscribirse, pero AWS puede tardar uno o dos días o rechazarla.

1. **SES → Account dashboard → Request production access** (o *View Get started page*).
2. Mail type: **Transactional**.
3. Website URL: `https://cortes.femride-demo.com`. Si todavía no responde, pon la URL del repositorio público o de la página del curso, y dilo en la descripción.
4. Use case description: pega este texto (AWS lo revisa en inglés), ajustando el dominio:

   ```text
   AvisaCorte is a university cloud computing project (final course project) that emails
   residents of Cali, Colombia, when a scheduled water or power outage will affect their
   neighborhood, and reminds them 12 hours before it starts.

   - Recipients: only people who subscribe themselves on our website. Subscription uses
     double opt-in: we send one confirmation email, and nothing else is sent unless the
     person clicks the confirmation link within 48 hours.
   - Content: transactional, plain-text notices (new outage, reminder, cancellation).
     No marketing, no purchased or rented lists.
   - Unsubscribe: every notice includes a one-click unsubscribe link that removes all of
     the person's subscriptions immediately.
   - Volume: a few hundred emails per month at most, sent from
     avisos@cortes.femride-demo.com with Easy DKIM and a DMARC record.
   - Bounces and complaints: we monitor the bounce and complaint rates in the SES
     reputation dashboard and remove any address that bounces or complains.
   ```

5. Additional contacts: tu correo y el de Sam. Preferred contact language: **English** o **Spanish**.
6. Acepta los términos y pulsa **Submit request**.

AWS responde por correo y en **Support Center → Your support cases**. Si hace preguntas, contesta en ese mismo caso. Mientras tanto, el Account dashboard sigue diciendo *Sandbox*.

**Si lo rechazan o no llega a tiempo:** la demo funciona igual con los destinatarios verificados de la sección 3. Avísale a Sam.

**Si lo aprueban:** dile a Sam. La cuota sube (normalmente a 14 correos por segundo). Se puede subir `CORREOS_POR_SEGUNDO` y la concurrencia de la Lambda, y reducir el permiso de SES del rol a la identidad del dominio. Los tres son cambios de spec, no se hacen solos.

Cumplir el texto de la solicitud depende de ti: revisa de vez en cuando **SES → Account dashboard → Reputation metrics** (rebotes y quejas). Si sube alguna tasa, avísale a Sam.

## 5. Verificar

1. **CA-I02.1**: en **SES → Identities**, `cortes.femride-demo.com` está **Verified** y su DKIM **Successful**.
2. **Correo de prueba**: en la identidad del dominio, **Send test email**:
   - From: `avisos@cortes.femride-demo.com`;
   - Scenario: *Custom*;
   - To: tu correo verificado.

   Llega a tu buzón. En Gmail, **⋮ → Show original** debe decir `DKIM: 'PASS'` y `DMARC: 'PASS'`.
3. **CA-I02.2**: en CloudShell, `dig +short TXT _dmarc.cortes.femride-demo.com` muestra `"v=DMARC1; p=none"` (si no hay `dig`, usa `nslookup -type=TXT _dmarc.cortes.femride-demo.com`).
4. **CA-I02.3**: las tres direcciones están **Verified**. Si pediste la salida del sandbox, anota la fecha en S1-05.
5. **CA-I02.6**: en Route 53, los únicos registros nuevos son los 3 `…._domainkey.cortes` y `_dmarc.cortes`. Nada del dominio raíz cambió.
6. Marca F03-T13 en `specs/features/F03-notificaciones/tasks.md` y S1-05 en `ROADMAP.md` cuando los puntos 1 a 5 estén en orden. La solicitud de la sección 4, si se pidió, no las bloquea. Avísale a Sam.

## Qué no tocar

- Ningún registro del dominio raíz ni de otros subdominios, en especial MX, SPF o DMARC del dominio raíz (CA-I02.6).
- No actives *Custom MAIL FROM* ni crees registros MX: el proyecto no recibe correo.
- No crees identidades en otras regiones.
- No envíes correos de prueba a direcciones de otras personas sin avisarles: cuentan en la reputación de la cuenta.
- Nada de Lightsail.

## Terraform

No aplica. Según el ADR-0004 (punto 1), la identidad de SES y la solicitud de producción se hacen una sola vez en la consola, como parte del aprendizaje. La Lambda solo necesita saber el remitente (`REMITENTE`) y el permiso de su rol (F03-T12).
