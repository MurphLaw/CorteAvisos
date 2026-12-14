# F03-T12 · Rol `avisacorte-notificador` de la Lambda

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.12, CA-I03.13) · Tarea: F03-T12, parte de S3-04 · Tiempo estimado: 20 minutos · Va **antes** de F03-T11 (`F03-T11-lambda-notificador.md`)

## Para qué sirve

- Un **rol de IAM** es una identidad sin contraseña que un servicio de AWS puede "ponerse" para actuar. La Lambda se pone el rol `avisacorte-notificador`, y solo puede hacer lo que su política permite.
- La **política de confianza** dice quién puede ponerse el rol: aquí, solo el servicio Lambda.
- La **política de permisos** dice qué puede hacer: leer el corte y los barrios, consultar las suscripciones, usar la cola, enviar correos desde `avisos@…`, leer la clave de tokens y escribir sus logs. Nada más (mínimo privilegio, constitución, sección 6).
- El **límite de permisos** `avisacorte-limite-permisos` es un techo: aunque alguien amplíe la política por error, el rol nunca podrá salir de los servicios del proyecto en `us-east-1`.

Un rol no cuesta nada.

## Por qué en CloudShell y no en la consola de IAM

Tus permisos (`avisacorte-roles-con-limite`) solo te dejan crear roles en la ruta `/avisacorte/` y con el límite puesto. La consola de IAM no deja elegir la ruta, así que el rol se crea con la línea de comandos. **AWS CloudShell** es una terminal dentro de la consola que usa tu sesión con MFA: no necesitas llaves.

Las dos políticas están en el repositorio, sin el ID de la cuenta ni el dominio:

- `infra/iam/politicas/avisacorte-notificador-confianza.json`
- `infra/iam/politicas/avisacorte-notificador-permisos.json`

Ábrelas y léelas antes de empezar: cada bloque tiene un `Sid` que dice para qué es.

## Pasos

1. Entra con MFA y revisa que la región sea **N. Virginia (us-east-1)**.
2. Abre **CloudShell** (el ícono `>_` en la barra de arriba).
3. Trae el repositorio. Si no puedes clonarlo (aún no eres colaborador, S1-06), pídele a Sam las dos políticas y súbelas con **Actions → Upload file**.

   ```bash
   git clone <url-del-repositorio> avisacorte
   cd avisacorte
   ```

4. Define el subdominio real del proyecto y obtén el ID de la cuenta. El ID solo vive en esta terminal: no lo escribas en el repositorio.

   ```bash
   SUBDOMINIO=cortes.tu-dominio.com
   CUENTA="$(aws sts get-caller-identity --query Account --output text)"
   ```

5. Completa las políticas con esos valores, en archivos temporales:

   ```bash
   rellenar() { sed -e "s/__CUENTA__/${CUENTA}/g" -e "s/__SUBDOMINIO__/${SUBDOMINIO}/g" "$1"; }
   rellenar infra/iam/politicas/avisacorte-notificador-confianza.json > /tmp/confianza.json
   rellenar infra/iam/politicas/avisacorte-notificador-permisos.json > /tmp/permisos.json
   grep -c "__" /tmp/permisos.json
   ```

   El último comando debe imprimir `0`: no queda ningún marcador sin reemplazar.

6. Crea el rol, en la ruta `/avisacorte/`, con el límite y las etiquetas:

   ```bash
   aws iam create-role \
     --role-name avisacorte-notificador \
     --path /avisacorte/ \
     --assume-role-policy-document file:///tmp/confianza.json \
     --permissions-boundary "arn:aws:iam::${CUENTA}:policy/avisacorte-limite-permisos" \
     --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
   ```

   Si responde `AccessDenied`, casi siempre falta la ruta o el límite: revisa que el comando sea igual al de arriba.

7. Agrégale la política de permisos (va dentro del rol, como política *inline*):

   ```bash
   aws iam put-role-policy \
     --role-name avisacorte-notificador \
     --policy-name avisacorte-notificador \
     --policy-document file:///tmp/permisos.json
   ```

## Verificar (CA-I03.12 y CA-I03.13)

1. En CloudShell:

   ```bash
   aws iam get-role --role-name avisacorte-notificador \
     --query 'Role.{Ruta:Path,Limite:PermissionsBoundary.PermissionsBoundaryArn,Etiquetas:Tags}'
   aws iam list-role-policies --role-name avisacorte-notificador
   ```

   Debe mostrar:
   - la ruta `/avisacorte/`;
   - un límite que termina en `policy/avisacorte-limite-permisos`;
   - las etiquetas `proyecto` y `responsable`;
   - la política `avisacorte-notificador`.

2. En la consola: **IAM → Roles → avisacorte-notificador**. Revisa:
   - **Permissions**: la política inline y, abajo, el *Permissions boundary*;
   - **Trust relationships**: solo `lambda.amazonaws.com`.
3. La prueba de verdad viene en F03-T11, paso 7: si la Lambda lee la clave, la cola y escribe logs, el rol está bien. El envío por SES se prueba cuando exista la identidad (F03-T13).
4. Marca F03-T12 en `specs/features/F03-notificaciones/tasks.md` y sigue con `F03-T11-lambda-notificador.md`.

## Qué no tocar

- No le adjuntes políticas administradas amplias (`AmazonDynamoDBFullAccess`, `AdministratorAccess`…): rompen el mínimo privilegio, aunque el límite las recorte.
- No crees el rol desde la consola de Lambda ("Create a new role with basic Lambda permissions"): queda fuera de `/avisacorte/` y sin límite.
- No subas al repositorio `/tmp/permisos.json` ni nada con el ID de la cuenta.

## Por qué la política es así

- **DynamoDB**: `GetItem` y `BatchGetItem` solo en `avisacorte-cortes` y `avisacorte-barrios`, y `Query` solo en `avisacorte-suscripciones`. No tiene `Scan` ni escritura: la Lambda solo lee (F03, CA-03.4).
- **SQS**: `ReceiveMessage`, `DeleteMessage` y `GetQueueAttributes` los usa el disparador para entregarle los mensajes; `SendMessage`, la Lambda para encolar un `correo` por destinatario.
- **SES**: el recurso es `identity/*` porque, mientras la cuenta está en sandbox, SES también revisa el permiso sobre las direcciones verificadas de los destinatarios. Para no abrirlo de más, la condición `ses:FromAddress` solo deja enviar desde `avisos@cortes.tu-dominio.com`, el `REMITENTE` de la Lambda.
- **SSM y KMS**: lee un solo parámetro, `/avisacorte/clave-tokens`, y puede descifrar solo a través de SSM.
- **Logs**: solo en su grupo, `/aws/lambda/avisacorte-notificador`. `CreateLogGroup` está por si alguien borra el grupo: lo crea otra vez (sin la retención de 14 días, que habría que volver a poner).

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, el rol pasa a `infra/terraform/app/`:

- `aws_iam_role.notificador`, con `path = "/avisacorte/"`, `permissions_boundary` apuntando a `avisacorte-limite-permisos` (con `data "aws_caller_identity"` para el ID de la cuenta) y la política de confianza;
- `aws_iam_role_policy.notificador`, con la política de permisos, leída del mismo JSON con `templatefile`.

Para no recrearlo: `terraform import aws_iam_role.notificador avisacorte-notificador`.
