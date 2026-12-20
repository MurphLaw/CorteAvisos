# S4-01 · Parte A · Roles de la tarea web

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.12, CA-I03.13) · Tareas: S4-01, F01-T12 y F02-T14 · Tiempo estimado: 20 minutos · Sigue la parte B (`S4-01-b-red-y-alb.md`)

S4-01 tiene tres partes, en este orden:

1. **A · Roles** (esta guía): las dos identidades del servicio web.
2. **B · Red y ALB** (`S4-01-b-red-y-alb.md`): grupos de seguridad, destino, balanceador, HTTPS y login de `/admin`.
3. **C · ECS y DNS** (`S4-01-c-ecs-y-dns.md`): primera imagen, clúster, definición de tarea, servicio y el registro `cortes.femride-demo.com`.

> **Si CloudShell se reinicia.** CloudShell cierra la sesión después de unos 20 minutos sin uso, y se pierden las variables. Antes de seguir, vuelve a correr `cd ~/avisacorte && source infra/consola/S4-01-variables.sh`: recupera por nombre todo lo que ya creaste.
>
> - Los archivos de `/tmp` también pueden perderse. Si un paso usa uno, vuelve a correr el `cat` o el `sed` que lo genera.
> - Si un comando de creación responde que el recurso ya existe (`Duplicate…`, `AlreadyExists…`, `EntityAlreadyExists`), no lo crees otra vez: sigue con el paso siguiente.
> - Los pasos que crean algo empiezan con `requiere …` o `certificado_emitido`. Si imprimen `Falta …` o que el certificado no está emitido, el comando que sigue no se ejecuta. No sigas con el resto del bloque: corrige primero lo que falta.

## Para qué sirve

Cada tarea de ECS usa dos roles (constitución, sección 6: un rol por componente):

- **`avisacorte-web-ejecucion`** lo usa **ECS** para arrancar la tarea: descargar la imagen de ECR y escribir los logs del contenedor. La app nunca lo ve.
- **`avisacorte-web-tarea`** lo usa **la app** mientras corre:
  - lee el catálogo de barrios;
  - guarda suscripciones y cortes;
  - encola avisos;
  - crea y borra los horarios de recordatorio, pasándole a Scheduler su rol `avisacorte-scheduler`;
  - lee la clave de tokens de SSM.

  No puede enviar correos: eso es solo de la Lambda (invariante 3).

Los nombres ya están fijados en `specs/02-arquitectura.md`, y el rol de despliegue (S4-02) solo puede pasarle a ECS estos dos. Un rol no cuesta nada.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**.
2. Tienen que existir las tablas y la clave (S2-04), la cola (F03-T11), ECR (S3-04) y el rol `avisacorte-scheduler` (F02-T12).
3. Se hace desde **CloudShell**, como F03-T12: tus permisos solo dejan crear roles en `/avisacorte/` y con el límite.
4. Las políticas están en el repositorio, sin el ID de la cuenta. Léelas antes; el `Sid` de cada bloque dice para qué es:
   - `infra/iam/politicas/avisacorte-web-confianza.json`: solo ECS puede usar los dos roles.
   - `infra/iam/politicas/avisacorte-web-ejecucion-permisos.json`
   - `infra/iam/politicas/avisacorte-web-tarea-permisos.json`

## Pasos

1. Trae los cambios y carga las variables:

   ```bash
   cd ~/avisacorte && git pull
   source infra/consola/S4-01-variables.sh
   ```

   El resumen debe mostrar `listo` en `CUENTA`, `COLA_URL` y `ROL_SCHEDULER_ARN`.
2. Completa las políticas en archivos temporales:

   ```bash
   rellenar() { sed -e "s/__CUENTA__/${CUENTA}/g" "$1"; }
   rellenar infra/iam/politicas/avisacorte-web-confianza.json > /tmp/web-confianza.json
   rellenar infra/iam/politicas/avisacorte-web-ejecucion-permisos.json > /tmp/web-ejecucion.json
   rellenar infra/iam/politicas/avisacorte-web-tarea-permisos.json > /tmp/web-tarea.json
   grep -c "__" /tmp/web-confianza.json /tmp/web-ejecucion.json /tmp/web-tarea.json
   ```

   El `grep` debe imprimir `0` para cada archivo.
3. Crea los dos roles, en la ruta `/avisacorte/`, con el límite y las etiquetas:

   ```bash
   requiere CUENTA && for rol in avisacorte-web-ejecucion avisacorte-web-tarea; do
     aws iam create-role \
       --role-name "$rol" \
       --path /avisacorte/ \
       --assume-role-policy-document file:///tmp/web-confianza.json \
       --permissions-boundary "arn:aws:iam::${CUENTA}:policy/avisacorte-limite-permisos" \
       --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
       --query Role.RoleName --output text
   done
   ```

   Debe imprimir los dos nombres. Si responde `AccessDenied`, casi siempre falta la ruta o el límite.
4. Agrega a cada uno su política *inline*:

   ```bash
   aws iam put-role-policy --role-name avisacorte-web-ejecucion \
     --policy-name avisacorte-web-ejecucion --policy-document file:///tmp/web-ejecucion.json
   aws iam put-role-policy --role-name avisacorte-web-tarea \
     --policy-name avisacorte-web-tarea --policy-document file:///tmp/web-tarea.json
   ```

## Verificar (CA-I03.12 y CA-I03.13)

```bash
for rol in avisacorte-web-ejecucion avisacorte-web-tarea; do
  aws iam get-role --role-name "$rol" \
    --query 'Role.{Rol:RoleName,Ruta:Path,Limite:PermissionsBoundary.PermissionsBoundaryArn,Etiquetas:Tags}'
  aws iam list-role-policies --role-name "$rol"
done
```

Cada rol debe tener:
- la ruta `/avisacorte/`;
- el límite `avisacorte-limite-permisos`;
- las etiquetas `proyecto` y `responsable`;
- su política *inline*, con el mismo nombre que el rol.

La prueba de verdad llega en la parte C: si la tarea arranca, el rol de ejecución está bien. Si `/health` y el formulario responden, el rol de la tarea también.

Marca en `specs/features/F01-suscripcion/tasks.md` (F01-T12) y en `specs/features/F02-cortes-admin/tasks.md` (F02-T14) que los permisos están creados, y sigue con la parte B.

## Qué no tocar

- No adjuntes `AmazonECSTaskExecutionRolePolicy` ni otras políticas administradas: dan más de lo necesario (por ejemplo, cualquier repositorio de ECR).
- No le agregues a `avisacorte-web-tarea` permisos de SES: la web nunca envía correos (invariante 3).
- No cambies los nombres de los roles: el rol de despliegue solo puede pasarle a ECS estos dos.
- No subas al repositorio `/tmp/*.json` ni nada con el ID de la cuenta.

## Cómo se verá en Terraform

`aws_iam_role.web_ejecucion` y `aws_iam_role.web_tarea`, con `path = "/avisacorte/"`, `permissions_boundary` y la confianza leída con `templatefile`, más un `aws_iam_role_policy` por rol con los mismos JSON. Para no recrearlos: `terraform import aws_iam_role.web_ejecucion avisacorte-web-ejecucion` (igual con el otro).
