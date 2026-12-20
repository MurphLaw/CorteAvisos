# X-14 · Corregir en AWS lo que se creó con `demride-demo.com`

Para: Sam (paso 1) y Carlos (el resto) · Spec: `specs/infra/I01-cuenta-y-accesos.md` (CA-I01.6) e `I02-dominio-y-correo.md` · Tarea: X-14 · Tiempo estimado: 30 minutos

## Qué pasó

Las guías decían `cortes.demride-demo.com`, pero el dominio del proyecto es **`femride-demo.com`**. El repositorio ya está corregido. Lo que se creó en AWS siguiendo las guías viejas quedó con el nombre equivocado, y hay que corregirlo antes de seguir con S3-05 y S4-01.

El subdominio correcto es **`cortes.femride-demo.com`**, y el remitente, **`avisos@cortes.femride-demo.com`**.

Haz solo los pasos de lo que ya creaste; los demás sáltalos.

## 1. Barandas de Carlos (Sam)

El script del usuario de Carlos se corrió con el subdominio equivocado. Mientras no se corrija, Route 53 le niega a Carlos los registros de `cortes.femride-demo.com`: los de SES, los de ACM y el alias del ALB.

En CloudShell, con tu usuario administrador:

```bash
cd ~/avisacorte && git pull
SUBDOMINIO=cortes.femride-demo.com bash infra/iam/crear-usuario-carlos.sh
```

La primera línea de la salida debe decir `Subdominio permitido en Route 53: cortes.femride-demo.com`. El script no cambia la contraseña de Carlos.

## 2. SES (F03-T13)

Una identidad de SES no se puede renombrar: se borra la equivocada y se crea la correcta.

1. **SES → Identities**: si existe `cortes.demride-demo.com`, ábrela → **Delete**. No borres las direcciones de correo verificadas (Sam, tú y el profesor): siguen sirviendo.
2. Repite las secciones 1 y 2 de `F03-T13-ses.md` con `cortes.femride-demo.com`: la identidad con Easy DKIM publicada en Route 53 y el registro DMARC.
   - Antes, revisa en **Route 53 → Hosted zones → femride-demo.com** si ya existe `_dmarc.cortes.femride-demo.com`. La consola completa el nombre con la zona, así que puede haber quedado bien.
3. **Solicitud de salida del sandbox:** si ya la enviaste, contesta en el mismo caso de **Support Center → Your support cases**. Avisa que el dominio correcto es `cortes.femride-demo.com` y el remitente `avisos@cortes.femride-demo.com`. Si todavía no la enviaste, usa la sección 4 de la guía tal cual, que ya está corregida.

## 3. Rol de la Lambda (F03-T12)

La política del rol `avisacorte-notificador` solo deja enviar desde el remitente equivocado. Repite los pasos 4, 5 y 7 de `F03-T12-rol-notificador.md`: el paso 4 ya trae `SUBDOMINIO=cortes.femride-demo.com`, y el `put-role-policy` reemplaza la política vieja.

Comprueba:

```bash
aws iam get-role-policy --role-name avisacorte-notificador --policy-name avisacorte-notificador \
  --query 'PolicyDocument.Statement[?Sid==`EnviarCorreosSoloDesdeElRemitente`].Condition' --output text
```

Debe mostrar `avisos@cortes.femride-demo.com`.

## 4. Variables de la Lambda (F03-T11)

Hazlo en la consola: **Lambda → avisacorte-notificador → Configuration → Environment variables → Edit**. Cambia solo estas dos:

| Key | Value |
| --- | --- |
| `REMITENTE` | `avisos@cortes.femride-demo.com` |
| `URL_PUBLICA` | `https://cortes.femride-demo.com` |

No uses `aws lambda update-function-configuration --environment`: reemplaza **todas** las variables por las que le pases.

## 5. Cognito, solo si ya hiciste F02-T13

El cliente `avisacorte-alb` tiene la URL de retorno equivocada. `update-user-pool-client` deja en su valor por defecto todo lo que no se le pasa, así que el comando lleva la configuración completa:

```bash
source infra/consola/S4-01-variables.sh
aws cognito-idp update-user-pool-client \
  --user-pool-id "$POOL_ID" --client-id "$CLIENTE" \
  --client-name avisacorte-alb \
  --allowed-o-auth-flows-user-pool-client \
  --allowed-o-auth-flows code \
  --allowed-o-auth-scopes openid email \
  --supported-identity-providers COGNITO \
  --callback-urls https://cortes.femride-demo.com/oauth2/idpresponse \
  --prevent-user-existence-errors ENABLED \
  --query 'UserPoolClient.{Nombre:ClientName,Retorno:CallbackURLs,Alcances:AllowedOAuthScopes}'
```

El secreto del cliente no cambia. Repite el login de prueba del paso 5.3 de `F02-T13-cognito.md`: debe terminar en `https://cortes.femride-demo.com/oauth2/idpresponse?code=…`.

## 6. Certificado, solo si ya pediste S3-05

Un certificado pedido para `cortes.demride-demo.com` nunca se va a validar. En **Certificate Manager**, bórralo (**Delete**) y vuelve a hacer `S3-05-certificado.md`.

## 7. Verificar

```bash
aws sesv2 list-email-identities --query 'EmailIdentities[?IdentityType==`DOMAIN`].IdentityName'
aws lambda get-function-configuration --function-name avisacorte-notificador \
  --query 'Environment.Variables.{Remitente:REMITENTE,Url:URL_PUBLICA}'
aws acm list-certificates --query 'CertificateSummaryList[].DomainName'
```

En ningún resultado debe aparecer `demride`. Marca X-14 en `ROADMAP.md` y avísale a Sam.
