# S4-01 · Parte B · Grupos de seguridad, destino y ALB con HTTPS y Cognito

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.9 en lo de red, CA-I03.10, CA-I03.13) · Tareas: S4-01 y F02-T13 (la regla del ALB) · Tiempo estimado: 40 minutos · Va después de la parte A y de S3-05, y antes de la parte C

> **Si CloudShell se reinicia.** CloudShell cierra la sesión después de unos 20 minutos sin uso, y se pierden las variables. Antes de seguir, vuelve a correr `cd ~/avisacorte && source infra/consola/S4-01-variables.sh`: recupera por nombre todo lo que ya creaste.
>
> - Los archivos de `/tmp` también pueden perderse. Si un paso usa uno, vuelve a correr el `cat` o el `sed` que lo genera.
> - Si un comando de creación responde que el recurso ya existe (`Duplicate…`, `AlreadyExists…`, `EntityAlreadyExists`), no lo crees otra vez: sigue con el paso siguiente.
> - Los pasos que crean algo empiezan con `requiere …` o `certificado_emitido`. Si imprimen `Falta …` o que el certificado no está emitido, el comando que sigue no se ejecuta. No sigas con el resto del bloque: corrige primero lo que falta.

## Para qué sirve

- El **ALB** (*Application Load Balancer*) `avisacorte-alb` es la puerta de entrada pública de la app. Recibe HTTPS con el certificado de S3-05, reparte las peticiones entre las tareas de ECS y, si una tarea falla su health check, deja de mandarle tráfico (invariante 2).
- Un **listener** es un puerto donde escucha el ALB:
  - el 80 solo redirige a HTTPS;
  - el 443 reenvía las peticiones a las tareas.
- La **regla `/admin*`** le pide a Cognito que autentique a la persona antes de reenviar la petición. Así la app no tiene login propio (invariante 6). El ALB le agrega a la petición el encabezado `x-amzn-oidc-data`, del que la app lee el correo.
- El **target group** (destino) `avisacorte-web` es la lista de tareas que reciben tráfico, con su health check en `/health`.
- Los **grupos de seguridad** son firewalls:
  - `avisacorte-alb` deja entrar 80 y 443 desde internet;
  - `avisacorte-web` deja entrar a las tareas **solo** desde el ALB, por el puerto 8080 (invariante 5).

**Costo: desde aquí empieza a correr el reloj.** El ALB cobra por hora aunque nadie lo use, más sus 2 IP públicas: aproximadamente USD 0,80 al día entre los dos (compáralo con la hoja "Presupuesto AWS — AvisaCorte"). Por eso se crea ahora y se borra al terminar el curso (S6-03).

## Antes de empezar

1. Entra con MFA, en **N. Virginia (us-east-1)**.
2. Tienen que existir el pool `avisacorte-admins` con su dominio y el cliente `avisacorte-alb` (F02-T13), y la parte A de esta guía.
3. **El certificado de S3-05 solo hace falta desde el paso 4b.** Si todavía está en *Pending validation*, avanza hasta el 4a y vuelve cuando esté emitido:

   | Paso | ¿Necesita el certificado emitido? |
   | --- | --- |
   | 1 a 3: grupos de seguridad, destino y ALB | No |
   | 4a: listener 80 | No |
   | 4b: listener 443 | **Sí**: AWS solo acepta un certificado emitido (*Issued*) |
   | 5: regla `/admin*` | **Sí**: va sobre el listener 443, y el login de Cognito en el ALB solo funciona con HTTPS |

   No hagas que el listener 80 reenvíe a la app para no esperar. Sin Cognito delante, cualquiera podría falsificar el encabezado `x-amzn-oidc-data` y entrar a `/admin`, porque la app no verifica su firma (F02, decisión 5).
4. Carga las variables:

   ```bash
   cd ~/avisacorte && git pull
   source infra/consola/S4-01-variables.sh
   ```

   Deben estar en `listo`: `VPC`, `SUBRED_1`, `SUBRED_2`, `POOL_ARN`, `DOMINIO_COGNITO` y `CLIENTE`. `CERT_ESTADO` debe decir `ISSUED` antes del paso 4b.
   - Si `VPC` sale vacía, la cuenta no tiene VPC por defecto. Avísale a Sam antes de seguir; no crees una VPC nueva.
   - Si `CERT_ARN` sale vacío, el certificado todavía no existe en us-east-1: haz S3-05.

## 1. Grupos de seguridad

```bash
requiere VPC && \
SG_ALB="$(aws ec2 create-security-group --group-name avisacorte-alb \
  --description "AvisaCorte: entrada publica HTTP y HTTPS al ALB" --vpc-id "$VPC" \
  --tag-specifications 'ResourceType=security-group,Tags=[{Key=proyecto,Value=avisacorte},{Key=responsable,Value=carlos},{Key=Name,Value=avisacorte-alb}]' \
  --query GroupId --output text)"
aws ec2 authorize-security-group-ingress --group-id "$SG_ALB" --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id "$SG_ALB" --protocol tcp --port 443 --cidr 0.0.0.0/0

SG_TAREAS="$(aws ec2 create-security-group --group-name avisacorte-web \
  --description "AvisaCorte: tareas web, solo trafico del ALB" --vpc-id "$VPC" \
  --tag-specifications 'ResourceType=security-group,Tags=[{Key=proyecto,Value=avisacorte},{Key=responsable,Value=carlos},{Key=Name,Value=avisacorte-web}]' \
  --query GroupId --output text)"
aws ec2 authorize-security-group-ingress --group-id "$SG_TAREAS" --protocol tcp --port 8080 \
  --source-group "$SG_ALB"
```

- La salida de los dos grupos queda abierta, que es el valor por defecto:
  - el ALB necesita salir a Cognito para el login;
  - las tareas necesitan salir a ECR, DynamoDB, SQS, Scheduler y SSM por internet. No hay NAT Gateway: las tareas tienen IP pública (invariante 5).
- La única entrada a las tareas es el puerto 8080 desde el grupo del ALB. No agregues `0.0.0.0/0` a `avisacorte-web`.

## 2. Destino (target group) `avisacorte-web`

```bash
requiere VPC && \
TG_ARN="$(aws elbv2 create-target-group --name avisacorte-web \
  --protocol HTTP --port 8080 --vpc-id "$VPC" --target-type ip \
  --health-check-protocol HTTP --health-check-path /health --matcher HttpCode=200 \
  --health-check-interval-seconds 15 --healthy-threshold-count 2 --unhealthy-threshold-count 3 \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query 'TargetGroups[0].TargetGroupArn' --output text)"
aws elbv2 modify-target-group-attributes --target-group-arn "$TG_ARN" \
  --attributes Key=deregistration_delay.timeout_seconds,Value=30
```

- `--target-type ip`: las tareas de Fargate se registran por su IP.
- El health check pide `/health` cada 15 segundos. Con 2 respuestas 200 seguidas la tarea recibe tráfico, y con 3 fallas sale.
- `deregistration_delay` de 30 s: al reemplazar una tarea, el ALB espera 30 s en lugar de 300 antes de sacarla, y los despliegues terminan antes.

## 3. Balanceador `avisacorte-alb`

```bash
requiere SUBRED_1 SUBRED_2 SG_ALB && \
ALB_ARN="$(aws elbv2 create-load-balancer --name avisacorte-alb \
  --type application --scheme internet-facing --ip-address-type ipv4 \
  --subnets "$SUBRED_1" "$SUBRED_2" --security-groups "$SG_ALB" \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text)"
aws elbv2 wait load-balancer-available --load-balancer-arns "$ALB_ARN"
```

La espera tarda unos 3 minutos. Va en dos zonas porque el ALB lo exige (CA-I03.10).

## 4. Listeners: 80 redirige y 443 reenvía

### 4a. Listener 80 (no necesita el certificado)

```bash
requiere ALB_ARN && aws elbv2 create-listener --load-balancer-arn "$ALB_ARN" --protocol HTTP --port 80 \
  --default-actions 'Type=redirect,RedirectConfig={Protocol=HTTPS,Port=443,StatusCode=HTTP_301}' \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query 'Listeners[0].Port' --output text
```

Debe imprimir `80`. Si responde `DuplicateListener`, ya lo habías creado: sigue.

### 4b. Listener 443 (necesita el certificado emitido)

```bash
certificado_emitido && requiere ALB_ARN TG_ARN CERT_ARN && \
L443="$(aws elbv2 create-listener --load-balancer-arn "$ALB_ARN" --protocol HTTPS --port 443 \
  --certificates CertificateArn="$CERT_ARN" --ssl-policy ELBSecurityPolicy-TLS13-1-2-2021-06 \
  --default-actions Type=forward,TargetGroupArn="$TG_ARN" \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query 'Listeners[0].ListenerArn' --output text)" && echo "Listener 443 creado"
```

Debe imprimir `Listener 443 creado`. `ELBSecurityPolicy-TLS13-1-2-2021-06` es la política TLS que AWS recomienda: acepta TLS 1.2 y 1.3.

## 5. Regla `/admin*`: login con Cognito antes de reenviar

```bash
cat > /tmp/acciones-admin.json <<EOF
[
  {
    "Type": "authenticate-cognito",
    "Order": 1,
    "AuthenticateCognitoConfig": {
      "UserPoolArn": "${POOL_ARN}",
      "UserPoolClientId": "${CLIENTE}",
      "UserPoolDomain": "${DOMINIO_COGNITO}",
      "Scope": "openid email",
      "OnUnauthenticatedRequest": "authenticate"
    }
  },
  { "Type": "forward", "Order": 2, "TargetGroupArn": "${TG_ARN}" }
]
EOF
requiere POOL_ARN CLIENTE DOMINIO_COGNITO TG_ARN L443 && \
aws elbv2 create-rule --listener-arn "$L443" --priority 10 \
  --conditions 'Field=path-pattern,Values=/admin*' \
  --actions file:///tmp/acciones-admin.json \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query 'Rules[0].Priority' --output text
```

Debe imprimir `10`. Si imprime `Falta L443`, el listener 443 no existe: vuelve al paso 4b. Si responde `PriorityInUse`, la regla ya existe: sigue.

- `Scope: "openid email"`: sin `email`, el encabezado no trae el correo y la app responde 401 (F02-T13).
- `OnUnauthenticatedRequest: authenticate`: quien no haya iniciado sesión va a la página de login de Cognito.
- `/admin*` cubre `/admin` y todo lo que empieza por `/admin/`. El resto de las rutas son públicas y pasan por la acción por defecto del 443.

## 6. Verificar (CA-I03.10 y CA-I03.13)

Todavía no hay tareas ni registro DNS: se prueba contra el nombre del ALB. `-k` ignora que el certificado no sea para ese nombre.

```bash
source infra/consola/S4-01-variables.sh
curl -s -o /dev/null -w 'http  %{http_code} -> %{redirect_url}\n' "http://${ALB_DNS}/health"
curl -sk -o /dev/null -w 'https %{http_code}\n' "https://${ALB_DNS}/health"
curl -sk -o /dev/null -w 'admin %{http_code} -> %{redirect_url}\n' "https://${ALB_DNS}/admin"
```

| Línea | Debe mostrar | Qué prueba |
| --- | --- | --- |
| `http` | `301 -> https://…` | El 80 redirige a HTTPS |
| `https` | `503` | El 443 responde. Es 503 porque todavía no hay tareas; eso es lo esperado |
| `admin` | `302 -> https://<dominio>.auth.us-east-1.amazoncognito.com/oauth2/authorize?…` | La regla manda a Cognito antes de llegar a la app |

En la consola, **EC2 → Load Balancers → avisacorte-alb**, revisa además:
- **Listeners and rules**: el 80 con la redirección, y el 443 con el certificado, la regla de prioridad 10 y la acción por defecto;
- **Tags**: `proyecto` y `responsable`, también en el target group y en los dos grupos de seguridad.

Sigue con la parte C (`S4-01-c-ecs-y-dns.md`).

## Qué no tocar

- **No crees un segundo ALB**: la constitución permite uno solo (sección 7).
- No abras el 8080 de `avisacorte-web` a internet, ni otros puertos.
- No cambies la prioridad ni la ruta de la regla de `/admin*`, ni quites `email` del alcance.
- No pongas el ALB como *internal*: tiene que ser accesible desde internet.
- Nada de Lightsail ni de otras regiones.

## Cómo se verá en Terraform

En `infra/terraform/app/`, que puede destruirse entre sesiones:
- `aws_security_group.alb` y `aws_security_group.web`, con sus reglas;
- `aws_lb.alb`;
- `aws_lb_target_group.web`, con su `health_check`;
- `aws_lb_listener.http`, con el bloque `redirect`;
- `aws_lb_listener.https`, con `certificate_arn`;
- `aws_lb_listener_rule.admin`, con un `action` de tipo `authenticate-cognito` y otro `forward`.

Destruir y volver a crear el ALB cambia su nombre DNS, pero el alias de la parte C lo sigue solo si Terraform también lo maneja.
