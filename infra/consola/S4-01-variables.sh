# Uso, en CloudShell y desde la carpeta del repositorio:
#   source infra/consola/S4-01-variables.sh
#
# Recupera por nombre los IDs y ARNs que usan las guías de S3-05, S4-01, S5-01 y S5-02, para no copiarlos a
# mano entre pasos ni entre sesiones de CloudShell. Solo lee: no crea ni cambia nada.
# Lo que todavía no existe queda vacío. No escribas estos valores en el repositorio.
#
# CloudShell cierra la sesión después de unos 20 minutos sin uso, y con ella se pierden estas
# variables. Si se reinicia, vuelve a correr el `source` antes de seguir.
#
# También define dos comprobaciones para usar antes de los pasos que crean algo:
#   requiere VAR1 VAR2 …    falla y dice qué falta si alguna variable está vacía
#   certificado_emitido     falla si el certificado de S3-05 todavía no está emitido

_valor() {
  local x
  x="$("$@" 2>/dev/null)"
  [ "$x" = "None" ] && x=""
  printf '%s' "$x"
}

export AWS_DEFAULT_REGION=us-east-1
SUBDOMINIO=cortes.femride-demo.com
ZONA_RAIZ=femride-demo.com

CUENTA="$(_valor aws sts get-caller-identity --query Account --output text)"

# Red: VPC por defecto y dos de sus subredes públicas, en zonas distintas (invariante 5).
VPC="$(_valor aws ec2 describe-vpcs --filters Name=is-default,Values=true \
  --query 'Vpcs[0].VpcId' --output text)"
SUBREDES="$(_valor aws ec2 describe-subnets \
  --filters Name=vpc-id,Values="$VPC" Name=default-for-az,Values=true \
  --query 'sort_by(Subnets,&AvailabilityZone)[0:2].SubnetId' --output text)"
SUBRED_1="$(printf '%s' "$SUBREDES" | awk '{print $1}')"
SUBRED_2="$(printf '%s' "$SUBREDES" | awk '{print $2}')"
SG_ALB="$(_valor aws ec2 describe-security-groups \
  --filters Name=vpc-id,Values="$VPC" Name=group-name,Values=avisacorte-alb \
  --query 'SecurityGroups[0].GroupId' --output text)"
SG_TAREAS="$(_valor aws ec2 describe-security-groups \
  --filters Name=vpc-id,Values="$VPC" Name=group-name,Values=avisacorte-web \
  --query 'SecurityGroups[0].GroupId' --output text)"

# Certificado (S3-05), balanceador y destino (S4-01, parte B).
# Si hay más de un certificado para el subdominio, se prefiere el emitido.
CERT_ARN="$(_valor aws acm list-certificates \
  --query "CertificateSummaryList[?DomainName=='${SUBDOMINIO}' && Status=='ISSUED'].CertificateArn | [0]" \
  --output text)"
if [ -z "$CERT_ARN" ]; then
  CERT_ARN="$(_valor aws acm list-certificates \
    --query "CertificateSummaryList[?DomainName=='${SUBDOMINIO}'].CertificateArn | [0]" --output text)"
fi
CERT_ESTADO=""
if [ -n "$CERT_ARN" ]; then
  CERT_ESTADO="$(_valor aws acm describe-certificate --certificate-arn "$CERT_ARN" \
    --query Certificate.Status --output text)"
fi
TG_ARN="$(_valor aws elbv2 describe-target-groups --names avisacorte-web \
  --query 'TargetGroups[0].TargetGroupArn' --output text)"
ALB_ARN="$(_valor aws elbv2 describe-load-balancers --names avisacorte-alb \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text)"
ALB_DNS="$(_valor aws elbv2 describe-load-balancers --names avisacorte-alb \
  --query 'LoadBalancers[0].DNSName' --output text)"
ALB_ZONA="$(_valor aws elbv2 describe-load-balancers --names avisacorte-alb \
  --query 'LoadBalancers[0].CanonicalHostedZoneId' --output text)"
L443=""
ALB_SUFIJO=""
if [ -n "$ALB_ARN" ]; then
  # Las métricas de CloudWatch nombran el ALB por el final de su ARN: app/avisacorte-alb/<id>.
  ALB_SUFIJO="${ALB_ARN#*:loadbalancer/}"
  L443="$(_valor aws elbv2 describe-listeners --load-balancer-arn "$ALB_ARN" \
    --query 'Listeners[?Port==`443`].ListenerArn | [0]' --output text)"
fi

# Cognito (F02-T13).
POOL_ID="$(_valor aws cognito-idp list-user-pools --max-results 60 \
  --query "UserPools[?Name=='avisacorte-admins'].Id | [0]" --output text)"
POOL_ARN=""
DOMINIO_COGNITO=""
CLIENTE=""
if [ -n "$POOL_ID" ]; then
  POOL_ARN="$(_valor aws cognito-idp describe-user-pool --user-pool-id "$POOL_ID" \
    --query 'UserPool.Arn' --output text)"
  DOMINIO_COGNITO="$(_valor aws cognito-idp describe-user-pool --user-pool-id "$POOL_ID" \
    --query 'UserPool.Domain' --output text)"
  CLIENTE="$(_valor aws cognito-idp list-user-pool-clients --user-pool-id "$POOL_ID" \
    --query "UserPoolClients[?ClientName=='avisacorte-alb'].ClientId | [0]" --output text)"
fi

# Cola, roles y zona DNS.
COLA_URL="$(_valor aws sqs get-queue-url --queue-name avisacorte-avisos \
  --query QueueUrl --output text)"
ROL_EJECUCION_ARN="$(_valor aws iam get-role --role-name avisacorte-web-ejecucion \
  --query Role.Arn --output text)"
ROL_TAREA_ARN="$(_valor aws iam get-role --role-name avisacorte-web-tarea \
  --query Role.Arn --output text)"
ROL_SCHEDULER_ARN="$(_valor aws iam get-role --role-name avisacorte-scheduler \
  --query Role.Arn --output text)"
ZONA_DNS="$(_valor aws route53 list-hosted-zones-by-name --dns-name "$ZONA_RAIZ" \
  --query "HostedZones[?Name=='${ZONA_RAIZ}.'].Id | [0]" --output text)"
ZONA_DNS="${ZONA_DNS#/hostedzone/}"

# Tema SNS de alertas (S5-02).
TEMA_ALERTAS="$(_valor aws sns list-topics \
  --query "Topics[?ends_with(TopicArn, ':avisacorte-alertas')].TopicArn | [0]" --output text)"

# Imagen más reciente de ECR (S4-01, parte C, paso 1).
ETIQUETA="$(_valor aws ecr describe-images --repository-name avisacorte-web \
  --query 'sort_by(imageDetails,&imagePushedAt)[-1].imageTags[0]' --output text)"
IMAGEN=""
if [ -n "$ETIQUETA" ] && [ -n "$CUENTA" ]; then
  IMAGEN="${CUENTA}.dkr.ecr.us-east-1.amazonaws.com/avisacorte-web:${ETIQUETA}"
fi

requiere() {
  local nombre falta=0
  for nombre in "$@"; do
    if [ -z "${!nombre}" ]; then
      echo "Falta ${nombre}: no sigas con este paso. Corre otra vez el source y revisa el paso que lo crea."
      falta=1
    fi
  done
  return "$falta"
}

certificado_emitido() {
  if [ "$CERT_ESTADO" = "ISSUED" ]; then
    return 0
  fi
  echo "El certificado de ${SUBDOMINIO} no está emitido (estado: ${CERT_ESTADO:-no existe}). Revisa S3-05 antes de seguir."
  return 1
}

# Resumen sin mostrar los valores: solo qué existe ya.
for _nombre in CUENTA VPC SUBRED_1 SUBRED_2 SG_ALB SG_TAREAS CERT_ARN TG_ARN ALB_ARN L443 \
  POOL_ARN DOMINIO_COGNITO CLIENTE COLA_URL ROL_EJECUCION_ARN ROL_TAREA_ARN \
  ROL_SCHEDULER_ARN ZONA_DNS IMAGEN ALB_SUFIJO TEMA_ALERTAS; do
  if [ -n "${!_nombre}" ]; then _estado="listo"; else _estado="todavía no existe"; fi
  printf '%-18s %s\n' "$_nombre" "$_estado"
done
printf '%-18s %s\n' "CERT_ESTADO" "${CERT_ESTADO:-todavía no existe} (debe ser ISSUED para el listener 443)"
unset _nombre _estado
