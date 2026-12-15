# I04-T07 · Acceso de GitHub a AWS: proveedor OIDC y rol `avisacorte-despliegue`

Para: Carlos · Spec: `specs/infra/I04-entrega-continua.md` (CA-I04.4, CA-I04.5) · Tarea: I04-T07, que es S4-02 (adelantada a la semana 2) · Tiempo estimado: 30 minutos

## Para qué sirve

Con este acceso, cada merge a `main` despliega solo: GitHub sube el código nuevo de la Lambda y, más adelante, la imagen nueva de la web. Para hacerlo, GitHub necesita entrar a AWS **sin guardar llaves** (constitución, sección 6).

- **OIDC (OpenID Connect)** es la forma en que GitHub demuestra quién es. En cada ejecución de un workflow, GitHub firma un token corto que dice "soy el repositorio X, rama `main`".
- El **proveedor de identidad** `token.actions.githubusercontent.com` le dice a la cuenta de AWS que confíe en los tokens que firma GitHub. Se crea una vez por cuenta.
- El **rol** `avisacorte-despliegue` es la identidad que GitHub "se pone" al desplegar. Las credenciales duran una hora y no quedan guardadas en ningún lado.
  - Su **política de confianza** decide quién puede ponérselo: solo un token de este repositorio y de la rama `main`. Un PR o cualquier otra rama no pueden.
  - Su **política de permisos** decide qué puede hacer: subir imágenes a ECR, registrar task definitions, actualizar el servicio `web` y cambiar el código de `avisacorte-notificador`. No puede leer datos, enviar correos, tocar IAM ni cambiar la configuración de la Lambda o del servicio.
  - El **límite** `avisacorte-limite-permisos` es el techo de siempre.

Ni el proveedor ni el rol cuestan nada.

## Antes de empezar

1. **No hace falta que ECR, ECS ni la Lambda existan todavía.** La política nombra los recursos por su ARN, y AWS acepta una política que nombra recursos que aún no existen. Los permisos empiezan a servir cuando cada recurso aparece: la Lambda en F03-T11, ECR en S3-04 y el clúster y el servicio en S4-01.
2. **Confirma los nombres de los roles de la tarea web.** I03 todavía no los fija. La política propone:
   - `avisacorte-web-ejecucion` (rol de ejecución);
   - `avisacorte-web-tarea` (rol de la tarea).

   Si vas a usar otros nombres en S3-04 o S4-01, avísale a Sam antes de seguir, para cambiarlos en `infra/iam/politicas/avisacorte-despliegue-permisos.json` y en `specs/02-arquitectura.md`.
3. **Pídele a Sam la URL del repositorio.** El paso 6 saca de ahí el propietario y el nombre, con las mayúsculas exactas que devuelve GitHub. Importan porque la condición de la política de confianza distingue mayúsculas: si una letra no coincide, GitHub no puede entrar.

Las políticas están en el repositorio, sin el ID de la cuenta ni el nombre del repositorio:

- `infra/iam/politicas/avisacorte-despliegue-confianza.json`
- `infra/iam/politicas/avisacorte-despliegue-permisos.json`

Léelas antes de empezar: el `Sid` de cada bloque dice para qué sirve.

## Pasos

### A. Proveedor de identidad (consola)

1. Entra con MFA. IAM es global, pero deja la región en **N. Virginia (us-east-1)** para el resto de los pasos.
2. Ve a **IAM → Identity providers**. Si ya existe `token.actions.githubusercontent.com`, no crees otro: pasa a la parte B. Si existe pero su audiencia no es `sts.amazonaws.com`, ábrelo y agrégala en **Add audience**.
3. Haz clic en **Add provider** y llena así:
   - **Provider type:** OpenID Connect.
   - **Provider URL:** `https://token.actions.githubusercontent.com`
   - **Audience:** `sts.amazonaws.com`
   - **Tags:** `proyecto` = `avisacorte` y `responsable` = `carlos`.
   - Si la consola pide la huella del certificado (*thumbprint*), usa **Get thumbprint**. AWS ya no la usa para GitHub, pero algunos formularios todavía la piden.
4. Haz clic en **Add provider**.

### B. Rol (CloudShell)

Tus permisos solo dejan crear roles en la ruta `/avisacorte/` y con el límite, y la consola de IAM no deja elegir la ruta. Por eso, igual que en F03-T12, el rol se crea desde **CloudShell**: el ícono `>_` en la barra de arriba, que usa tu sesión con MFA.

5. Trae el repositorio, que es público:

   ```bash
   git clone <url-del-repositorio> avisacorte
   cd avisacorte
   ```

6. Define los valores reales. No los escribes a mano:
   - el propietario y el repositorio salen del clon, y GitHub devuelve sus mayúsculas exactas, aunque hayas escrito la URL en minúsculas;
   - GitHub devuelve también sus ID numéricos, que van en el `sub` del token (`repo:<propietario>@<id>/<repositorio>@<id>:…`);
   - la cuenta sale de tu sesión.

   Solo viven en esta terminal: no los escribas en el repositorio.

   ```bash
   RUTA="$(git remote get-url origin | sed -e 's#^https://github.com/##' -e 's#\.git$##')"
   INFO="$(curl -s "https://api.github.com/repos/${RUTA}")"
   PROPIETARIO="$(echo "$INFO" | jq -r .owner.login)"
   PROPIETARIO_ID="$(echo "$INFO" | jq -r .owner.id)"
   REPOSITORIO="$(echo "$INFO" | jq -r .name)"
   REPOSITORIO_ID="$(echo "$INFO" | jq -r .id)"
   CUENTA="$(aws sts get-caller-identity --query Account --output text)"
   echo "propietario=${PROPIETARIO}@${PROPIETARIO_ID} repositorio=${REPOSITORIO}@${REPOSITORIO_ID} cuenta=${CUENTA}"
   ```

   El `echo` debe mostrar los cinco valores. Si muestra `propietario=null` o un valor vacío, la URL del paso 5 está mal: vuelve a clonar con la URL que te dio Sam.

7. Completa las políticas con esos valores, en archivos temporales:

   ```bash
   rellenar() {
     sed -e "s/__CUENTA__/${CUENTA}/g" \
         -e "s/__PROPIETARIO__/${PROPIETARIO}/g" \
         -e "s/__PROPIETARIO_ID__/${PROPIETARIO_ID}/g" \
         -e "s/__REPOSITORIO__/${REPOSITORIO}/g" \
         -e "s/__REPOSITORIO_ID__/${REPOSITORIO_ID}/g" "$1"
   }
   rellenar infra/iam/politicas/avisacorte-despliegue-confianza.json > /tmp/confianza.json
   rellenar infra/iam/politicas/avisacorte-despliegue-permisos.json > /tmp/permisos.json
   grep -c "__" /tmp/confianza.json /tmp/permisos.json
   grep ':sub' /tmp/confianza.json
   ```

   El primer `grep` debe imprimir `0` para cada archivo. El segundo debe mostrar `repo:<propietario>@<número>/<repositorio>@<número>:ref:refs/heads/main`. Compara los nombres letra por letra con el que muestra la página del repositorio en GitHub.

8. Crea el rol en la ruta `/avisacorte/`, con el límite y las etiquetas:

   ```bash
   aws iam create-role \
     --role-name avisacorte-despliegue \
     --path /avisacorte/ \
     --description "GitHub Actions despliega AvisaCorte desde main (I04)" \
     --assume-role-policy-document file:///tmp/confianza.json \
     --permissions-boundary "arn:aws:iam::${CUENTA}:policy/avisacorte-limite-permisos" \
     --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
   ```

   Si responde `MalformedPolicyDocument` y menciona el proveedor, falta la parte A o el proveedor quedó con otra URL. Si responde `AccessDenied`, casi siempre falta la ruta o el límite.

9. Agrégale la política de permisos como política *inline*:

   ```bash
   aws iam put-role-policy \
     --role-name avisacorte-despliegue \
     --policy-name avisacorte-despliegue \
     --policy-document file:///tmp/permisos.json
   ```

10. Copia el ARN del rol y entrégaselo a Sam **por un canal privado**, no en un issue, un PR ni el repositorio. Sam lo guarda en GitHub como el secreto `ROL_DESPLIEGUE_ARN` en I04-T08. Va como secreto y no como variable porque el repositorio es público: GitHub enmascara los secretos en los logs.

    ```bash
    aws iam get-role --role-name avisacorte-despliegue --query Role.Arn --output text
    ```

## Verificar (CA-I04.4 y CA-I04.5)

1. En CloudShell:

   ```bash
   aws iam list-open-id-connect-providers
   aws iam get-role --role-name avisacorte-despliegue \
     --query 'Role.{Ruta:Path,Limite:PermissionsBoundary.PermissionsBoundaryArn,Etiquetas:Tags,Confianza:AssumeRolePolicyDocument.Statement[0].Condition}'
   aws iam list-role-policies --role-name avisacorte-despliegue
   ```

   Debe mostrar:
   - un proveedor que termina en `oidc-provider/token.actions.githubusercontent.com`;
   - la ruta `/avisacorte/`;
   - un límite que termina en `policy/avisacorte-limite-permisos`;
   - las etiquetas `proyecto` y `responsable`;
   - en la confianza, `StringEquals` con `aud = sts.amazonaws.com` y el `sub` de `main`;
   - la política `avisacorte-despliegue`.

2. En la consola, abre **IAM → Roles → avisacorte-despliegue → Trust relationships**. Debe aparecer solo el proveedor federado, con las dos condiciones. No debe haber `StringLike` ni comodines (`*`) en el `sub`.
3. La prueba de verdad la hace Sam en I04-T08, en dos partes:
   - Un merge a `main` con `DESPLEGAR_LAMBDA = si` debe pasar el paso "configure-aws-credentials" y subir el código de la Lambda. Para eso, la Lambda tiene que existir (F03-T11).
   - Un despliegue lanzado a mano desde otra rama debe fallar en ese mismo paso con `Not authorized to perform sts:AssumeRoleWithWebIdentity`. Así se comprueba que solo `main` entra.
4. Marca I04-T07 en `specs/infra/I04-tasks.md` y S4-02 en `ROADMAP.md`. Sam pasa CA-I04.4 y CA-I04.5 a "Aprobada" cuando tú los apruebes.

## Si GitHub no puede entrar

El paso "Configure AWS credentials" falla con `Not authorized to perform sts:AssumeRoleWithWebIdentity` también cuando el intento viene de `main`. AWS da el mismo mensaje si el ARN del secreto no existe o si el token no cumple la confianza. CloudTrail dice cuál de los dos es (tarda de 5 a 15 minutos en mostrar el intento):

```bash
aws cloudtrail lookup-events --region us-east-1 \
  --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRoleWithWebIdentity \
  --max-results 3 --query 'Events[].CloudTrailEvent' --output text \
  | jq '{hora: .eventTime, error: .errorCode, recursos: .resources, quien: .userIdentity.principalId}'
aws iam get-role --role-name avisacorte-despliegue \
  --query 'Role.[Arn, AssumeRolePolicyDocument.Statement[0].Condition]'
```

- `quien` termina en el `sub` que mandó GitHub. Si no es idéntico al `sub` de la confianza, corrígela con los pasos 6 y 7 y aplica `aws iam update-assume-role-policy --role-name avisacorte-despliegue --policy-document file:///tmp/confianza.json`.
- Si el `sub` coincide, el problema es el ARN: dale a Sam de nuevo la salida del paso 10 para que reemplace el secreto.

## Qué no tocar

- **No cambies el `sub` a `StringLike` ni le pongas `*`** (por ejemplo, `repo:<propietario>/*`). Así cualquier rama, PR o repositorio del propietario podría desplegar en producción.
- **No uses *environments* de GitHub** en las condiciones: cambian el `sub` del token, y I04 los deja fuera de alcance.
- **No le adjuntes políticas administradas** (`AmazonEC2ContainerRegistryFullAccess`, `AmazonECS_FullAccess`, `AWSLambda_FullAccess`…). Rompen el mínimo privilegio, aunque el límite las recorte.
- **No crees usuarios de IAM ni llaves de acceso para GitHub.** Esto existe justamente para no tenerlas.
- **No borres el proveedor OIDC** aunque no lo uses más: es uno por cuenta y otro proyecto de Sam podría usarlo. Pregúntale antes.
- **No subas al repositorio** `/tmp/*.json`, el ARN del rol ni nada con el ID de la cuenta.

## Por qué la política es así

- **ECR:**
  - `GetAuthorizationToken` es el login de Docker. AWS no admite limitarlo a un recurso, por eso va con `*`.
  - Las demás acciones son las que usa `docker push`, y solo valen sobre `avisacorte-web`.
- **Task definitions:** `DescribeTaskDefinition` y `RegisterTaskDefinition` no admiten un recurso concreto en IAM, por eso van con `*`. El rol puede registrar revisiones, pero no puede usarlas sin `PassRole` ni ponerlas en otro servicio que no sea `web`.
- **`ecs:TagResource`:** solo sirve para etiquetar al registrar (condición `ecs:CreateAction`) y solo sobre revisiones de `avisacorte-web`. Cada revisión copia las etiquetas `proyecto` y `responsable` de la anterior (invariante 9).
- **Servicio:** `UpdateService` y `DescribeServices` valen solo sobre `service/avisacorte/web`.
- **`iam:PassRole`:** la revisión nueva lleva los mismos roles que la anterior, y ECS exige permiso para "pasarlos". Vale solo para los dos roles de la tarea web y solo hacia `ecs-tasks.amazonaws.com`.
- **Lambda:** el rol cambia el código y lo lee para esperar a que la actualización termine. No puede cambiar la configuración: las variables, la memoria, el timeout, la concurrencia y el disparador siguen siendo tuyos.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, todo esto pasa a `infra/terraform/app/`:

- `aws_iam_openid_connect_provider.github`, con `url = "https://token.actions.githubusercontent.com"` y `client_id_list = ["sts.amazonaws.com"]`;
- `aws_iam_role.despliegue`, con `path = "/avisacorte/"`, `permissions_boundary` y la confianza leída con `templatefile` del mismo JSON;
- `aws_iam_role_policy.despliegue`, con la política de permisos.

Para no recrearlos:

- `terraform import aws_iam_openid_connect_provider.github <arn-del-proveedor>`
- `terraform import aws_iam_role.despliegue avisacorte-despliegue`
