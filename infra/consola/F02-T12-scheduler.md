# F02-T12 · Grupo de horarios `avisacorte` y rol `avisacorte-scheduler`

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.7, CA-I03.13) · Tareas: F02-T12, parte de S3-04 · Tiempo estimado: 25 minutos

## Para qué sirve

- **EventBridge Scheduler** dispara una acción a una hora exacta. AvisaCorte lo usa para los recordatorios: al registrar un corte, la app crea un horario único `avisacorte-recordatorio-<corte_id>` para 12 horas antes del inicio. A esa hora, Scheduler deja un mensaje `recordatorio` en la cola `avisacorte-avisos`, y la Lambda envía los correos (invariante 7). Después de dispararse, el horario se borra solo.
- Un **grupo de horarios** agrupa los horarios del proyecto. Los horarios no admiten etiquetas; el grupo sí, y por eso las etiquetas del proyecto van en el grupo.
- El **rol** `avisacorte-scheduler` es la identidad que Scheduler usa para escribir en la cola. Solo puede hacer `sqs:SendMessage` en `avisacorte-avisos`, y solo los horarios del grupo `avisacorte` pueden usarlo.

Costo: la capa gratuita cubre 14 millones de invocaciones al mes. Para la demo es USD 0.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**.
2. Tiene que existir la cola `avisacorte-avisos` (F03-T11). Para la verificación también tiene que estar la Lambda con su disparador.
3. El rol se crea desde **CloudShell**, como en F03-T12: tus permisos solo dejan crear roles en la ruta `/avisacorte/` y con el límite, y la consola de IAM no deja elegir la ruta.
4. Las dos políticas están en el repositorio, sin el ID de la cuenta. Léelas antes de empezar:
   - `infra/iam/politicas/avisacorte-scheduler-confianza.json`
   - `infra/iam/politicas/avisacorte-scheduler-permisos.json`

## 1. Grupo de horarios

En CloudShell:

```bash
aws scheduler create-schedule-group \
  --name avisacorte \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
```

El nombre debe ser exactamente `avisacorte`: la app lo usa como `SCHEDULER_GRUPO` (`specs/02-arquitectura.md`).

## 2. Rol `avisacorte-scheduler`

1. Trae los cambios del repositorio y obtén el ID de la cuenta. El ID solo vive en esta terminal: no lo escribas en el repositorio.

   ```bash
   cd ~/avisacorte && git pull
   CUENTA="$(aws sts get-caller-identity --query Account --output text)"
   ```

   Si `cd` falla porque no tienes la carpeta, clónala primero: `git clone <url-del-repositorio> ~/avisacorte`.
2. Completa las políticas en archivos temporales:

   ```bash
   rellenar() { sed -e "s/__CUENTA__/${CUENTA}/g" "$1"; }
   rellenar infra/iam/politicas/avisacorte-scheduler-confianza.json > /tmp/scheduler-confianza.json
   rellenar infra/iam/politicas/avisacorte-scheduler-permisos.json > /tmp/scheduler-permisos.json
   grep -c "__" /tmp/scheduler-confianza.json /tmp/scheduler-permisos.json
   ```

   El `grep` debe imprimir `0` para cada archivo.
3. Crea el rol en la ruta `/avisacorte/`, con el límite y las etiquetas:

   ```bash
   aws iam create-role \
     --role-name avisacorte-scheduler \
     --path /avisacorte/ \
     --description "EventBridge Scheduler deja los recordatorios en la cola de avisos (I03)" \
     --assume-role-policy-document file:///tmp/scheduler-confianza.json \
     --permissions-boundary "arn:aws:iam::${CUENTA}:policy/avisacorte-limite-permisos" \
     --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
   ```

   Si responde `AccessDenied`, casi siempre falta la ruta o el límite.
4. Agrégale la política de permisos como política *inline*:

   ```bash
   aws iam put-role-policy \
     --role-name avisacorte-scheduler \
     --policy-name avisacorte-scheduler \
     --policy-document file:///tmp/scheduler-permisos.json
   ```

## 3. Verificar (CA-I03.7 y CA-I03.13)

1. **Grupo y rol:**

   ```bash
   aws scheduler get-schedule-group --name avisacorte --query '{Nombre:Name,Estado:State}'
   aws scheduler list-tags-for-resource \
     --resource-arn "arn:aws:scheduler:us-east-1:${CUENTA}:schedule-group/avisacorte"
   aws iam get-role --role-name avisacorte-scheduler \
     --query 'Role.{Arn:Arn,Ruta:Path,Limite:PermissionsBoundary.PermissionsBoundaryArn,Etiquetas:Tags}'
   aws iam list-role-policies --role-name avisacorte-scheduler
   ```

   Debe mostrar el grupo `ACTIVE` con sus dos etiquetas, el rol en `/avisacorte/` con el límite y las etiquetas, y la política `avisacorte-scheduler`.
2. **Un horario de prueba llega a la cola.** Crea un horario único para dentro de 3 minutos, en hora de Colombia, como los que crea la app. El mensaje es inválido a propósito (`version: 2`), para que la Lambda no envíe ningún correo:

   ```bash
   cat > /tmp/destino-prueba.json <<EOF
   {
     "Arn": "arn:aws:sqs:us-east-1:${CUENTA}:avisacorte-avisos",
     "RoleArn": "arn:aws:iam::${CUENTA}:role/avisacorte/avisacorte-scheduler",
     "Input": "{\"version\": 2, \"tipo\": \"prueba-scheduler\"}"
   }
   EOF
   aws scheduler create-schedule \
     --name avisacorte-prueba \
     --group-name avisacorte \
     --schedule-expression "at($(TZ=America/Bogota date -d '+3 minutes' +%Y-%m-%dT%H:%M:%S))" \
     --schedule-expression-timezone America/Bogota \
     --flexible-time-window Mode=OFF \
     --action-after-completion DELETE \
     --target file:///tmp/destino-prueba.json
   ```

   Unos 3 minutos después:
   - En **CloudWatch → Log groups → /aws/lambda/avisacorte-notificador** aparece `inválido: version distinta de 1`. Eso prueba que Scheduler pudo usar el rol y escribir en la cola.
   - `aws scheduler list-schedules --group-name avisacorte --query 'Schedules[].Name'` ya no muestra `avisacorte-prueba`, porque se borró al dispararse.
   - Como el mensaje es inválido, termina en `avisacorte-avisos-dlq` después de 3 intentos. Bórralo de ahí al terminar, como en F03-T11.
3. **Si el log no aparece en 5 minutos:** revisa en **EventBridge → Scheduler → Schedules** (grupo `avisacorte`) si el horario sigue ahí. Si falló al usar el rol, casi siempre la confianza no coincide con el grupo. Compara `aws iam get-role --role-name avisacorte-scheduler --query 'Role.AssumeRolePolicyDocument'` con el paso 2.2, y bórralo con `aws scheduler delete-schedule --name avisacorte-prueba --group-name avisacorte`.
4. **Para S4-01, anota cómo obtener el ARN del rol.** La app lo recibe en `SCHEDULER_ROL_ARN`, y debe incluir la ruta: `arn:aws:iam::<cuenta>:role/avisacorte/avisacorte-scheduler`. Se saca con `aws iam get-role --role-name avisacorte-scheduler --query Role.Arn --output text`. No lo escribas en el repositorio.
5. Marca F02-T12 en `specs/features/F02-cortes-admin/tasks.md` y avísale a Sam.

## Qué no tocar

- **No borres el grupo `avisacorte`**: borrarlo borra también todos los recordatorios pendientes de los cortes.
- No le agregues permisos al rol. Scheduler no necesita leer la cola ni usar KMS: la cola usa el cifrado SSE-SQS de F03-T11, que no pide permisos de KMS. Si alguien cambia la cola a una llave KMS propia, los recordatorios fallan.
- No crees horarios a mano en el grupo, salvo la prueba de esta guía: los de los cortes los crea y los borra la app.
- No subas al repositorio `/tmp/*.json` ni nada con el ID de la cuenta.
- Nada de Lightsail ni de otras regiones.

## Qué viene en S4-01

El rol de la tarea web va a necesitar `scheduler:CreateSchedule` y `scheduler:DeleteSchedule` sobre `schedule/avisacorte/*`, y `iam:PassRole` solo sobre este rol (F02-T14). Eso va en la guía de S4-01, no aquí.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, pasa a `infra/terraform/app/`:

- `aws_scheduler_schedule_group.avisacorte`, con las etiquetas;
- `aws_iam_role.scheduler`, con `path = "/avisacorte/"`, `permissions_boundary` y la confianza leída con `templatefile` del mismo JSON;
- `aws_iam_role_policy.scheduler`, con la política de permisos.

Los horarios de los cortes no van en Terraform: los crea la app.

Para no recrearlos: `terraform import aws_scheduler_schedule_group.avisacorte avisacorte` y `terraform import aws_iam_role.scheduler avisacorte-scheduler`.
