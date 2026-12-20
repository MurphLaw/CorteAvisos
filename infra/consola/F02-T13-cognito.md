# F02-T13 · Pool de usuarios `avisacorte-admins` en Cognito

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.8, CA-I03.13) · Tareas: F02-T13 (la parte del pool; la regla del ALB va en S4-01), parte de S3-04 · Tiempo estimado: 30 minutos

## Para qué sirve

- **Cognito** guarda los usuarios que pueden entrar a `/admin`: solo Sam y tú. La app no tiene login propio (invariante 6): en S4-01 el ALB le pide a Cognito que autentique a quien abra `/admin*`, y solo después le pasa la petición a la app, con el correo de la persona en el encabezado `x-amzn-oidc-data`.
- El **pool de usuarios** es el directorio con esas cuentas. Va **sin registro abierto**: nadie puede crearse una cuenta, solo un administrador.
- El **dominio** es la dirección de la página de login que muestra Cognito (`https://<prefijo>.auth.us-east-1.amazoncognito.com`).
- El **cliente de aplicación** `avisacorte-alb` es la ficha que usa el ALB para pedir el login. Necesita un secreto, el flujo *authorization code* y los alcances `openid` y `email`. Sin `email`, el encabezado no trae el correo y la app responde 401 (F02, decisión 5).

Costo: con 2 usuarios, USD 0. La capa gratuita cubre 10.000 usuarios activos al mes en los planes Lite y Essentials. No elijas el plan Plus, que cobra por usuario.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**.
2. Todo se hace desde **CloudShell**. El asistente nuevo de la consola de Cognito le pone al pool un nombre automático ("User pool - …") que después no se puede cambiar. Desde la línea de comandos el nombre queda exacto.
3. Ten a mano los correos de Sam y el tuyo. Cada uno recibirá una invitación con una contraseña temporal que vence en 7 días.

## 1. Pool de usuarios

```bash
POOL="$(aws cognito-idp create-user-pool \
  --pool-name avisacorte-admins \
  --username-attributes email \
  --auto-verified-attributes email \
  --admin-create-user-config AllowAdminCreateUserOnly=true \
  --deletion-protection ACTIVE \
  --user-pool-tags proyecto=avisacorte,responsable=carlos \
  --query UserPool.Id --output text)"
echo "$POOL"
```

- `--username-attributes email`: se entra con el correo.
- `AllowAdminCreateUserOnly=true`: sin registro abierto (CA-I03.8). La página de login no muestra "Sign up".
- `--deletion-protection ACTIVE`: evita borrar el pool por error.

El `echo` muestra el ID del pool (`us-east-1_…`). Si cierras CloudShell, recupéralo así:

```bash
POOL="$(aws cognito-idp list-user-pools --max-results 60 \
  --query "UserPools[?Name=='avisacorte-admins'].Id" --output text)"
```

## 2. Dominio de la página de login

El prefijo debe ser único en toda la región, entre todas las cuentas de AWS, y no puede contener `aws`, `amazon` ni `cognito`. Primero comprueba si `avisacorte` está libre:

```bash
aws cognito-idp describe-user-pool-domain --domain avisacorte \
  --query DomainDescription.UserPoolId --output text
```

- Si imprime `None`, está libre: usa `DOMINIO=avisacorte`.
- Si imprime un ID, ya es de otra cuenta: usa `DOMINIO=avisacorte-admin` y vuelve a comprobarlo.

```bash
DOMINIO=avisacorte
aws cognito-idp create-user-pool-domain --domain "$DOMINIO" --user-pool-id "$POOL"
```

Queda la página clásica de login de Cognito, que es la que usa el ALB.

## 3. Cliente de aplicación para el ALB

```bash
CLIENTE="$(aws cognito-idp create-user-pool-client \
  --user-pool-id "$POOL" \
  --client-name avisacorte-alb \
  --generate-secret \
  --allowed-o-auth-flows-user-pool-client \
  --allowed-o-auth-flows code \
  --allowed-o-auth-scopes openid email \
  --supported-identity-providers COGNITO \
  --callback-urls https://cortes.demride-demo.com/oauth2/idpresponse \
  --prevent-user-existence-errors ENABLED \
  --query UserPoolClient.ClientId --output text)"
echo "$CLIENTE"
```

- `--generate-secret`: el ALB lo exige. No necesitas verlo ni copiarlo: el ALB lo lee de Cognito.
- `code` y `openid email`: el flujo y los alcances que pide la regla `/admin*` del ALB (F02-T13).
- La URL de retorno siempre es `https://<dominio de la app>/oauth2/idpresponse`. Es la ruta del ALB que recibe la respuesta de Cognito, no una ruta de la app.
- `--prevent-user-existence-errors ENABLED`: si alguien prueba un correo que no existe, el error no revela si la cuenta existe.

## 4. Usuarios de Sam y tuyo

Repite con cada correo:

```bash
CORREO="<correo>"
aws cognito-idp admin-create-user \
  --user-pool-id "$POOL" \
  --username "$CORREO" \
  --user-attributes Name=email,Value="$CORREO" Name=email_verified,Value=true \
  --desired-delivery-mediums EMAIL
```

Cognito envía la invitación desde `no-reply@verificationemail.com`, con la contraseña temporal. Puede caer en spam: avísale a Sam.

## 5. Verificar (CA-I03.8 y CA-I03.13)

1. **Pool sin registro abierto, y sus etiquetas:**

   ```bash
   aws cognito-idp describe-user-pool --user-pool-id "$POOL" \
     --query 'UserPool.{Nombre:Name,SoloAdmin:AdminCreateUserConfig.AllowAdminCreateUserOnly,Proteccion:DeletionProtection,Plan:UserPoolTier,Dominio:Domain,Etiquetas:UserPoolTags}'
   ```

   Debe mostrar `avisacorte-admins`, `true`, `ACTIVE`, el dominio y las dos etiquetas. El plan debe ser `LITE` o `ESSENTIALS`; si dice `PLUS`, cámbialo en la consola (**Cognito → User pools → avisacorte-admins → Settings → Feature plan**).
2. **Cliente:**

   ```bash
   aws cognito-idp describe-user-pool-client --user-pool-id "$POOL" --client-id "$CLIENTE" \
     --query 'UserPoolClient.{Nombre:ClientName,Flujos:AllowedOAuthFlows,Alcances:AllowedOAuthScopes,Retorno:CallbackURLs,TieneSecreto:ClientSecret!=`null`}'
   ```

   Debe mostrar `avisacorte-alb`, `code`, `openid` y `email`, la URL de retorno y `TieneSecreto: true`.
3. **Login de prueba, que además fija las contraseñas definitivas.** Arma la dirección de login:

   ```bash
   echo "https://${DOMINIO}.auth.us-east-1.amazoncognito.com/login?client_id=${CLIENTE}&response_type=code&scope=openid+email&redirect_uri=https://cortes.demride-demo.com/oauth2/idpresponse"
   ```

   Ábrela en el navegador y entra con tu correo y la contraseña temporal. Cognito pide una contraseña nueva y después te manda a `https://cortes.demride-demo.com/oauth2/idpresponse?code=…`.
   - **Que esa página no cargue es lo esperado**: todavía no existe el ALB (S4-01).
   - Lo que importa es que la barra de direcciones muestre `?code=`: el login funcionó.

   Pásale la dirección a Sam para que haga lo mismo con su invitación.
4. **Los dos usuarios quedaron confirmados:**

   ```bash
   aws cognito-idp list-users --user-pool-id "$POOL" \
     --query 'Users[].{Correo:Attributes[?Name==`email`]|[0].Value,Estado:UserStatus}'
   ```

   Deben estar los dos en `CONFIRMED`. `FORCE_CHANGE_PASSWORD` quiere decir que esa persona todavía no hizo el paso 3.
5. Marca en F02-T13 (`specs/features/F02-cortes-admin/tasks.md`) que el pool y el cliente están hechos. La tarea sigue abierta hasta la regla del ALB (S4-01). Avísale a Sam.

## Qué necesita S4-01

La regla `/admin*` del ALB pide tres datos. Se obtienen por nombre, así que no hace falta anotarlos en ningún lado:

```bash
POOL="$(aws cognito-idp list-user-pools --max-results 60 --query "UserPools[?Name=='avisacorte-admins'].Id" --output text)"
aws cognito-idp describe-user-pool --user-pool-id "$POOL" --query 'UserPool.{Arn:Arn,Dominio:Domain}'
aws cognito-idp list-user-pool-clients --user-pool-id "$POOL" \
  --query "UserPoolClients[?ClientName=='avisacorte-alb'].ClientId" --output text
```

No escribas en el repositorio el ARN del pool, que lleva el número de la cuenta, ni el secreto del cliente.

## Qué no tocar

- No actives el registro abierto (*self-registration*) ni agregues proveedores externos (Google, Facebook).
- No crees usuarios para otras personas sin hablarlo con Sam: cualquiera en el pool puede crear, editar y cancelar cortes.
- No cambies la URL de retorno ni quites `email` de los alcances: el login de `/admin` deja de funcionar o la app responde 401.
- No elijas el plan Plus ni actives funciones de seguridad avanzada: cobran por usuario.
- No borres el dominio: el ALB lo usa para la página de login.
- Nada de Lightsail ni de otras regiones.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, pasa a `infra/terraform/app/`:

- `aws_cognito_user_pool.admins`, con `username_attributes = ["email"]`, `admin_create_user_config { allow_admin_create_user_only = true }` y `deletion_protection = "ACTIVE"`;
- `aws_cognito_user_pool_domain.admins`;
- `aws_cognito_user_pool_client.alb`, con `generate_secret = true`, `allowed_oauth_flows = ["code"]`, `allowed_oauth_scopes = ["openid", "email"]` y la URL de retorno.

Los usuarios no van en Terraform: sus contraseñas quedarían en el estado.

Para no recrearlos: `terraform import aws_cognito_user_pool.admins <id-del-pool>`, y lo mismo con el dominio y el cliente.
