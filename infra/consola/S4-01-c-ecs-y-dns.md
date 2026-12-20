# S4-01 · Parte C · Primera imagen, clúster, servicio web y DNS

Para: Carlos, con un paso de Sam · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.9, CA-I03.11, CA-I03.13, CA-I03.14) e `I02-dominio-y-correo.md` (CA-I02.5) · Tareas: S4-01, y desbloquea S4-03 (I04-T09) · Tiempo estimado: 45 minutos · Va después de las partes A y B

> **Si CloudShell se reinicia.** CloudShell cierra la sesión después de unos 20 minutos sin uso, y se pierden las variables. Antes de seguir, vuelve a correr `cd ~/avisacorte && source infra/consola/S4-01-variables.sh`: recupera por nombre todo lo que ya creaste.
>
> - Los archivos de `/tmp` también pueden perderse. Si un paso usa uno, vuelve a correr el `cat` o el `sed` que lo genera.
> - Si un comando de creación responde que el recurso ya existe (`Duplicate…`, `AlreadyExists…`, `EntityAlreadyExists`), no lo crees otra vez: sigue con el paso siguiente.
> - Los pasos que crean algo empiezan con `requiere …` o `certificado_emitido`. Si imprimen `Falta …` o que el certificado no está emitido, el comando que sigue no se ejecuta. No sigas con el resto del bloque: corrige primero lo que falta.

## Para qué sirve

- **ECS** (Elastic Container Service) corre el contenedor de la app. Con **Fargate**, AWS pone la máquina: solo se dice cuánta CPU y memoria usa cada tarea.
- El **clúster** `avisacorte` agrupa los servicios del proyecto.
- La **definición de tarea** (*task definition*) `avisacorte-web` es la receta de cada tarea:
  - qué imagen corre;
  - con cuánta CPU y memoria;
  - con qué variables de entorno;
  - con qué roles (parte A);
  - a qué grupo de logs escribe.

  Cada cambio crea una revisión nueva (`avisacorte-web:1`, `:2`…).
- El **servicio** `web` mantiene corriendo el número de tareas pedido. Las registra en el target group de la parte B y, en cada despliegue, reemplaza las tareas sin cortar el servicio. Si la versión nueva no arranca, vuelve sola a la anterior: es el *circuit breaker* (CA-I03.11).
- El **registro alias** `cortes.femride-demo.com` en Route 53 apunta al ALB (CA-I02.5).

Costo de una tarea (0,25 vCPU y 0,5 GB) con su IP pública: unos USD 0,40 al día. Se suma al ALB de la parte B.

## Por qué hay un paso de Sam en medio

El pipeline (`deploy.yml`, I04) solo **actualiza** un servicio que ya existe: lee la definición de tarea vigente y le cambia la imagen. Pero para crear la primera definición de tarea hace falta una imagen en ECR, y la imagen la sube el pipeline. La primera vez se arranca así:

1. Sam lanza el pipeline. Sube la imagen a ECR y **falla en el último paso**, porque todavía no hay servicio. Es lo esperado.
2. Tú creas la definición de tarea con esa imagen, y luego el servicio.
3. Desde ahí, cada merge a `main` despliega solo.

## Antes de empezar

1. Partes A y B terminadas, y la verificación de la parte B en orden.
   - **El certificado solo hace falta desde el paso 5.** Los pasos 1 a 4 se pueden hacer mientras se emite.
   - El paso 5 sí lo necesita: ECS solo acepta un target group que reciba tráfico de un listener, y ese listener es el 443 de la parte B (paso 4b). Sin él, `create-service` falla con *target group does not have an associated load balancer*.
   - El paso 6 funciona sin el certificado, pero hasta entonces el dominio no abre por HTTPS.
2. El catálogo de barrios cargado (S2-04, ya hecho): la app lo lee una sola vez por proceso (ADR-0006).
3. Carga las variables:

   ```bash
   cd ~/avisacorte && git pull
   source infra/consola/S4-01-variables.sh
   ```

   Todo debe estar en `listo`. Las excepciones: `IMAGEN`, que aparece después del paso 1, y `L443`, que puede faltar hasta que el certificado esté emitido. Si `ZONA_DNS` sale vacío, avísale a Sam: la zona `femride-demo.com` no aparece en esta cuenta.

## 1. Primera imagen (Sam)

1. En GitHub: **Settings → Secrets and variables → Actions → Variables**, crea `DESPLEGAR_WEB` = `si`.
2. **Actions → deploy → Run workflow**, en la rama `main`.
3. El trabajo `web` debe pasar "Construir y subir la imagen" y fallar en "Desplegar en el servicio web". Avísale a Carlos.

Carlos comprueba que la imagen llegó. El `source` arma su nombre completo en `IMAGEN`, con la imagen más reciente de ECR:

```bash
source infra/consola/S4-01-variables.sh
requiere IMAGEN && echo "$ETIQUETA"
```

La etiqueta es el SHA del commit: 40 letras y números. Si imprime `Falta IMAGEN`, la imagen todavía no subió.

## 2. Grupo de logs, con retención de 14 días (CA-I03.14)

```bash
aws logs create-log-group --log-group-name /ecs/avisacorte-web \
  --tags proyecto=avisacorte,responsable=carlos
aws logs put-retention-policy --log-group-name /ecs/avisacorte-web --retention-in-days 14
```

El nombre debe ser exactamente `/ecs/avisacorte-web`: el rol de ejecución (parte A) solo puede escribir ahí.

## 3. Clúster `avisacorte`

```bash
aws ecs create-cluster --cluster-name avisacorte \
  --capacity-providers FARGATE \
  --settings name=containerInsights,value=disabled \
  --tags key=proyecto,value=avisacorte key=responsable,value=carlos \
  --query cluster.status --output text
```

Debe imprimir `ACTIVE`. Container Insights queda apagado por ahora: cobra, y se enciende en S5-02 solo para las semanas 5 y 6 (CA-I05.4).

Si responde que falta el rol vinculado al servicio (*service-linked role* `AWSServiceRoleForECS`), avísale a Sam: lo crea AWS la primera vez que se usa ECS en la cuenta, y puede necesitar sus permisos.

## 4. Definición de tarea `avisacorte-web`

```bash
cat > /tmp/tarea-web.json <<EOF
{
  "family": "avisacorte-web",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "256",
  "memory": "512",
  "runtimePlatform": { "operatingSystemFamily": "LINUX", "cpuArchitecture": "X86_64" },
  "executionRoleArn": "${ROL_EJECUCION_ARN}",
  "taskRoleArn": "${ROL_TAREA_ARN}",
  "containerDefinitions": [
    {
      "name": "web",
      "image": "${IMAGEN}",
      "essential": true,
      "portMappings": [{ "containerPort": 8080, "protocol": "tcp" }],
      "environment": [
        { "name": "APP_ENV", "value": "prod" },
        { "name": "AWS_REGION", "value": "us-east-1" },
        { "name": "TABLA_BARRIOS", "value": "avisacorte-barrios" },
        { "name": "TABLA_SUSCRIPCIONES", "value": "avisacorte-suscripciones" },
        { "name": "TABLA_CORTES", "value": "avisacorte-cortes" },
        { "name": "COLA_AVISOS_URL", "value": "${COLA_URL}" },
        { "name": "SCHEDULER_GRUPO", "value": "avisacorte" },
        { "name": "SCHEDULER_ROL_ARN", "value": "${ROL_SCHEDULER_ARN}" },
        { "name": "PARAM_CLAVE_TOKENS", "value": "/avisacorte/clave-tokens" },
        { "name": "URL_PUBLICA", "value": "https://cortes.femride-demo.com" },
        { "name": "HORAS_RECORDATORIO", "value": "12" }
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/avisacorte-web",
          "awslogs-region": "us-east-1",
          "awslogs-stream-prefix": "web"
        }
      }
    }
  ],
  "tags": [
    { "key": "proyecto", "value": "avisacorte" },
    { "key": "responsable", "value": "carlos" }
  ]
}
EOF
grep -cE '"(value|image|executionRoleArn|taskRoleArn)": ""' /tmp/tarea-web.json
requiere ROL_EJECUCION_ARN ROL_TAREA_ARN IMAGEN COLA_URL ROL_SCHEDULER_ARN && \
aws ecs register-task-definition --cli-input-json file:///tmp/tarea-web.json \
  --query 'taskDefinition.{Familia:family,Revision:revision}'
```

- El `grep` debe imprimir `0`: ningún valor quedó vacío. Si no, falta algo de las partes A o B, o la imagen del paso 1. Vuelve a correr el `source` y el paso 1.
- `APP_ENV=prod` va escrita a propósito (CA-I03.9). Sin ella, la app arranca en modo local y firma los enlaces con la clave de desarrollo, que es pública.
- Las variables son las de `specs/02-arquitectura.md`.
  - `SCHEDULER_ROL_ARN` incluye la ruta `/avisacorte/`.
  - `HORAS_RECORDATORIO` queda en 12. Para la prueba de F03-T14 se baja a 1 con una revisión nueva, y después se vuelve a subir.
- El nombre del contenedor debe ser `web`: el pipeline busca ese nombre para cambiar la imagen.
- Las etiquetas se copian a cada revisión que registra el pipeline (invariante 9).

## 5. Servicio `web`

```bash
requiere SUBRED_1 SUBRED_2 SG_TAREAS TG_ARN L443 && \
aws ecs create-service --cluster avisacorte --service-name web \
  --task-definition avisacorte-web --desired-count 1 \
  --launch-type FARGATE --platform-version LATEST \
  --network-configuration "awsvpcConfiguration={subnets=[${SUBRED_1},${SUBRED_2}],securityGroups=[${SG_TAREAS}],assignPublicIp=ENABLED}" \
  --load-balancers "targetGroupArn=${TG_ARN},containerName=web,containerPort=8080" \
  --health-check-grace-period-seconds 60 \
  --deployment-configuration "maximumPercent=200,minimumHealthyPercent=100,deploymentCircuitBreaker={enable=true,rollback=true}" \
  --enable-ecs-managed-tags --propagate-tags SERVICE \
  --tags key=proyecto,value=avisacorte key=responsable,value=carlos \
  --query service.status --output text
aws ecs wait services-stable --cluster avisacorte --services web
```

- `assignPublicIp=ENABLED`: sin IP pública, la tarea no puede descargar la imagen ni hablar con DynamoDB, porque no hay NAT Gateway (invariante 5). El grupo `avisacorte-web` solo deja entrar al ALB.
- `minimumHealthyPercent=100` y `maximumPercent=200`: en cada despliegue arranca la tarea nueva antes de apagar la vieja (CA-I03.11).
- `deploymentCircuitBreaker` con `rollback=true`: si la versión nueva no queda sana, vuelve sola a la anterior (CA-I03.11).
- `--health-check-grace-period-seconds 60`: la app tiene un minuto para arrancar antes de que cuente el health check.

La espera tarda de 2 a 5 minutos. Si pasan 10 minutos sin terminar, ve a "Si la tarea no arranca".

## 6. Registro `cortes.femride-demo.com` → ALB (CA-I02.5)

```bash
cat > /tmp/alias.json <<EOF
{
  "Comment": "AvisaCorte: cortes.femride-demo.com apunta al ALB (CA-I02.5)",
  "Changes": [
    {
      "Action": "CREATE",
      "ResourceRecordSet": {
        "Name": "cortes.femride-demo.com",
        "Type": "A",
        "AliasTarget": {
          "HostedZoneId": "${ALB_ZONA}",
          "DNSName": "${ALB_DNS}",
          "EvaluateTargetHealth": true
        }
      }
    }
  ]
}
EOF
requiere ZONA_DNS ALB_ZONA ALB_DNS && \
aws route53 change-resource-record-sets --hosted-zone-id "$ZONA_DNS" \
  --change-batch file:///tmp/alias.json --query ChangeInfo.Status --output text
```

- `CREATE` y no `UPSERT`: si ya existiera un registro con ese nombre, falla en lugar de pisarlo.
- Es un alias A y no un CNAME: las consultas a un alias del ALB no se cobran (I02).
- Puede tardar unos minutos en verse desde afuera.

## 7. Verificar

1. **La app responde por su nombre.** Si `curl` dice que no encuentra el nombre, espera 2 minutos y repite:

   ```bash
   curl -s https://cortes.femride-demo.com/health; echo
   curl -s -o /dev/null -w 'http %{http_code} -> %{redirect_url}\n' http://cortes.femride-demo.com/
   ```

   Debe mostrar `{"estado":"ok"}` y `http 301 -> https://cortes.femride-demo.com/`.
2. **En el navegador:**
   - `https://cortes.femride-demo.com` muestra el formulario con los barrios agrupados por comuna. Esa es la verificación de F05-T08, junto con Sam.
   - `https://cortes.femride-demo.com/admin` lleva al login de Cognito y, al entrar, muestra el panel de cortes. Si el panel responde 401, al alcance de la regla le falta `email` (parte B, paso 5).
3. **CA-I03.9 y CA-I03.11:**

   ```bash
   aws ecs describe-services --cluster avisacorte --services web \
     --query 'services[0].{Estado:status,Corriendo:runningCount,Deseadas:desiredCount,IpPublica:networkConfiguration.awsvpcConfiguration.assignPublicIp,Minimo:deploymentConfiguration.minimumHealthyPercent,Maximo:deploymentConfiguration.maximumPercent,CircuitBreaker:deploymentConfiguration.deploymentCircuitBreaker}'
   aws elbv2 describe-target-health --target-group-arn "$TG_ARN" \
     --query 'TargetHealthDescriptions[].TargetHealth.State'
   aws ecs describe-task-definition --task-definition avisacorte-web \
     --query 'taskDefinition.{Cpu:cpu,Memoria:memory,AppEnv:containerDefinitions[0].environment[?name==`APP_ENV`].value|[0]}'
   ```

   Debe mostrar:
   - el servicio `ACTIVE`, con 1 de 1 tareas corriendo;
   - `ENABLED`, 100 y 200;
   - el circuit breaker con `enable` y `rollback` en `true`;
   - el destino `healthy`;
   - `256`, `512` y `prod`.
4. **CA-I03.14:** `aws logs describe-log-groups --log-group-name-prefix /ecs/avisacorte-web --query 'logGroups[].retentionInDays'` muestra `14`.
5. **CA-I03.13:** el clúster, el servicio y la definición de tarea tienen `proyecto` y `responsable`. Revísalo en la pestaña **Tags** de cada uno, en la consola de ECS.
6. **El pipeline ya despliega solo (Sam, I04-T09).** Sam vuelve a lanzar **Actions → deploy → Run workflow** en `main`. Esta vez el trabajo `web` termina en verde, y `aws ecs describe-services --cluster avisacorte --services web --query 'services[0].taskDefinition'` muestra una revisión nueva.
7. Marca S4-01 en `ROADMAP.md` y avísale a Sam. Siguen I04-T09 e I04-T10 (S4-03, Sam), F03-T14 cuando SES confirme, y la demo de S4-05.

## Si la tarea no arranca

Primero mira qué dicen el servicio y los logs:

```bash
aws ecs describe-services --cluster avisacorte --services web --query 'services[0].events[:5].message'
aws ecs describe-tasks --cluster avisacorte \
  --tasks $(aws ecs list-tasks --cluster avisacorte --desired-status STOPPED --query 'taskArns[:1]' --output text) \
  --query 'tasks[0].{Motivo:stoppedReason,Contenedor:containers[0].reason}'
aws logs tail /ecs/avisacorte-web --since 15m
```

| Lo que aparece | Qué pasó | Qué hacer |
| --- | --- | --- |
| `CannotPullContainerError` | La tarea no pudo descargar la imagen | Revisa `assignPublicIp=ENABLED`, la etiqueta de la imagen (paso 1) y la política del rol de ejecución (parte A) |
| `ResourceInitializationError` y el grupo de logs | El grupo `/ecs/avisacorte-web` no existe o tiene otro nombre | Paso 2 |
| En los logs: `Faltan variables obligatorias en prod: …` | Falta una variable en la definición de tarea | Paso 4, y registra una revisión nueva |
| En los logs: `AccessDeniedException` o `ParameterNotFound` con `ssm` | La tarea no pudo leer la clave de tokens | Política del rol de la tarea (parte A) y parámetro de S2-04 |
| En los eventos: `failed ELB health checks` | El ALB no llega al puerto 8080 de la tarea | El grupo `avisacorte-web` debe aceptar 8080 desde `avisacorte-alb` (parte B, paso 1) |
| En los eventos: `circuit breaker` y `rolling back` | La versión no quedó sana y ECS volvió atrás | La causa está en las filas anteriores |

Para cambiar una variable después: en **ECS → Task definitions → avisacorte-web → Create new revision**, edita la variable, guarda, y en el servicio `web` haz **Update** con la revisión nueva. El pipeline copia siempre la revisión vigente, así que el cambio se conserva en los despliegues siguientes.

## Qué no tocar

- No subas `desiredCount` a mano para "probar escala": eso es el autoscaling de S5-01.
- No cambies el nombre del contenedor (`web`), de la familia (`avisacorte-web`), del clúster ni del servicio: el pipeline y el rol de despliegue los buscan por nombre.
- No quites `APP_ENV=prod`.
- No pongas las tareas sin IP pública ni crees un NAT Gateway: está prohibido sin ADR (constitución, sección 7).
- No toques registros del dominio raíz ni de otros subdominios.
- No enciendas Container Insights aquí: va en S5-02.

## Cómo se verá en Terraform

En `infra/terraform/app/`:

- `aws_cloudwatch_log_group.web` (`retention_in_days = 14`);
- `aws_ecs_cluster.avisacorte`;
- `aws_ecs_task_definition.web`, con `lifecycle { ignore_changes = [container_definitions] }` porque la imagen la cambia el pipeline;
- `aws_ecs_service.web`, con `deployment_circuit_breaker`, `network_configuration`, `load_balancer` e `ignore_changes = [task_definition]`;
- `aws_route53_record.web`, de tipo alias.

Si `app/` se destruye entre sesiones, al recrearlo hace falta otra vez la imagen del paso 1, que sigue en ECR.
