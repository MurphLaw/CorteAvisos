# S5-02 · Container Insights, alarmas y dashboard `avisacorte`

Para: Carlos · Spec: `specs/infra/I05-observabilidad-y-escala.md` (CA-I05.2, CA-I05.3, CA-I05.4) · Tarea: S5-02 · Tiempo estimado: 45 minutos

> **Si CloudShell se reinicia,** vuelve a correr `cd ~/avisacorte && source infra/consola/S4-01-variables.sh` y, si ya ibas por el paso 3, también la función `alarma` del paso 3. Si un paso empieza con `requiere …` e imprime `Falta …`, el comando no se ejecuta: corrige primero lo que falta.

## Para qué sirve

Es el punto 5 del objetivo final: que el equipo, y el profesor en la demo, vean cómo está el servicio.

- **CloudWatch** guarda las métricas que publican los servicios: latencia del ALB, CPU de las tareas, mensajes en las colas, errores de la Lambda.
- **Container Insights** agrega métricas de ECS que no vienen por defecto, como `RunningTaskCount` (cuántas tareas corren). Con esa métrica el dashboard muestra el autoscaling de S5-01 subiendo de 1 a 3 o más tareas. Cobra, por eso se enciende solo en las semanas 5 y 6 (CA-I05.4).
- Una **alarma** vigila una métrica y avisa cuando pasa de un límite.
- El tema **SNS** `avisacorte-alertas` reparte ese aviso por correo a Sam y a ti.
- El **dashboard** `avisacorte` junta en una sola página las gráficas que se muestran en la demo.

Costo aproximado (compáralo con la hoja "Presupuesto AWS — AvisaCorte"):
- 7 alarmas: unos USD 0,70 al mes;
- el dashboard: gratis, porque la cuenta tiene 3 dashboards gratis;
- SNS por correo: gratis con este volumen;
- Container Insights: unos USD 3 a 4 por las dos semanas. Por eso se apaga en S6-03.

## Antes de empezar

1. Entra con MFA, en **N. Virginia (us-east-1)**.
2. Tienen que existir el servicio `web` y el ALB (S4-01), las colas y la Lambda (F03-T11). Mejor si S5-01 ya está, para ver el autoscaling en el dashboard.
3. Ten a mano el correo de Sam y el tuyo.
4. Carga las variables:

   ```bash
   cd ~/avisacorte && git pull
   source infra/consola/S4-01-variables.sh
   ```

   `ALB_SUFIJO` debe decir `listo`. `TEMA_ALERTAS` aparece después del paso 2.

## 1. Encender Container Insights (CA-I05.4)

```bash
aws ecs update-cluster-settings --cluster avisacorte \
  --settings name=containerInsights,value=enabled \
  --query 'cluster.settings'
```

Debe mostrar `containerInsights` en `enabled`. Usa `enabled` y **no** `enhanced`, que cobra más. Las métricas aparecen en el espacio `ECS/ContainerInsights` unos 5 minutos después.

## 2. Tema SNS `avisacorte-alertas` y suscripciones

```bash
TEMA_ALERTAS="$(aws sns create-topic --name avisacorte-alertas \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos \
  --query TopicArn --output text)"
for correo in "<correo-de-sam>" "<tu-correo>"; do
  aws sns subscribe --topic-arn "$TEMA_ALERTAS" --protocol email \
    --notification-endpoint "$correo" --query SubscriptionArn --output text
done
```

- Cambia los dos correos antes de correrlo.
- `create-topic` no duplica: si el tema ya existe, devuelve el mismo ARN.
- Cada uno recibe un correo de `no-reply@sns.amazonaws.com` con **Confirm subscription**. Hasta que lo abran, la suscripción dice `pending confirmation` y no les llega ningún aviso.

## 3. Alarmas (CA-I05.2)

Primero define una función que pone lo que todas las alarmas tienen en común: el aviso al tema SNS, las etiquetas y que la falta de datos no cuente como problema. Sin tráfico, varias métricas no publican nada, y eso no debe disparar alarmas.

```bash
alarma() {
  local nombre="$1" descripcion="$2"; shift 2
  aws cloudwatch put-metric-alarm --alarm-name "$nombre" --alarm-description "$descripcion" \
    --alarm-actions "$TEMA_ALERTAS" --treat-missing-data notBreaching \
    --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos "$@" \
    && echo "Alarma lista: $nombre"
}
```

Después crea las 7 alarmas:

```bash
requiere TEMA_ALERTAS ALB_SUFIJO && {

alarma avisacorte-alb-latencia-p95 "Latencia p95 del ALB mayor a 1 s durante 5 minutos" \
  --namespace AWS/ApplicationELB --metric-name TargetResponseTime \
  --dimensions Name=LoadBalancer,Value="$ALB_SUFIJO" \
  --extended-statistic p95 --period 60 --evaluation-periods 5 --datapoints-to-alarm 5 \
  --threshold 1 --comparison-operator GreaterThanThreshold

alarma avisacorte-alb-5xx "Más de 5 respuestas 5xx de la app en 5 minutos" \
  --namespace AWS/ApplicationELB --metric-name HTTPCode_Target_5XX_Count \
  --dimensions Name=LoadBalancer,Value="$ALB_SUFIJO" \
  --statistic Sum --period 300 --evaluation-periods 1 \
  --threshold 5 --comparison-operator GreaterThanThreshold

alarma avisacorte-cola-antiguedad "El mensaje más viejo de la cola de avisos lleva más de 5 minutos" \
  --namespace AWS/SQS --metric-name ApproximateAgeOfOldestMessage \
  --dimensions Name=QueueName,Value=avisacorte-avisos \
  --statistic Maximum --period 300 --evaluation-periods 1 \
  --threshold 300 --comparison-operator GreaterThanThreshold

alarma avisacorte-dlq-mensajes "Hay mensajes en la DLQ: algún aviso o correo falló 3 veces" \
  --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible \
  --dimensions Name=QueueName,Value=avisacorte-avisos-dlq \
  --statistic Maximum --period 300 --evaluation-periods 1 \
  --threshold 0 --comparison-operator GreaterThanThreshold

alarma avisacorte-lambda-errores "La Lambda notificador tuvo errores en 5 minutos" \
  --namespace AWS/Lambda --metric-name Errors \
  --dimensions Name=FunctionName,Value=avisacorte-notificador \
  --statistic Sum --period 300 --evaluation-periods 1 \
  --threshold 0 --comparison-operator GreaterThanThreshold

alarma avisacorte-lambda-throttles "La Lambda notificador fue limitada (throttles) en 5 minutos" \
  --namespace AWS/Lambda --metric-name Throttles \
  --dimensions Name=FunctionName,Value=avisacorte-notificador \
  --statistic Sum --period 300 --evaluation-periods 1 \
  --threshold 0 --comparison-operator GreaterThanThreshold

alarma avisacorte-ses-rebotes "La tasa de rebotes de SES pasa del 2 %" \
  --namespace AWS/SES --metric-name Reputation.BounceRate \
  --statistic Maximum --period 3600 --evaluation-periods 1 \
  --threshold 0.02 --comparison-operator GreaterThanThreshold

}
```

Debe imprimir 7 veces `Alarma lista: …`. Si corres el bloque otra vez, cada alarma se reemplaza por la misma; no se duplica.

- **Latencia:** son 5 minutos seguidos con el p95 por encima de 1 segundo, el mismo límite de CA-04.11.
- **Errores y throttles de la Lambda:** CA-I05.2 los pide juntos. Van en dos alarmas porque así cada correo dice cuál de los dos pasó.
- **Rebotes de SES:** la tasa va de 0 a 1, así que el 2 % es `0.02`. En el sandbox, un envío rechazado a una dirección no verificada no cuenta como rebote.

## 4. Vaciar la DLQ de los mensajes de prueba

La alarma de la DLQ salta si hay cualquier mensaje. Ahí quedaron los mensajes inválidos de las pruebas de F03-T11 y F02-T12. Revisa cuántos hay:

```bash
DLQ_URL="$(aws sqs get-queue-url --queue-name avisacorte-avisos-dlq --query QueueUrl --output text)"
aws sqs get-queue-attributes --queue-url "$DLQ_URL" \
  --attribute-names ApproximateNumberOfMessages --query Attributes
```

Si hay mensajes, míralos primero en **SQS → avisacorte-avisos-dlq → Send and receive messages → Poll for messages**. Los de prueba llevan `"version": 2`: el `{"version": 2, "tipo": "aviso"}` de F03-T11 y el `prueba-scheduler` de F02-T12. Si **todos** son así, vacía la cola:

```bash
aws sqs purge-queue --queue-url "$DLQ_URL"
```

Si alguno lleva `"version": 1`, es un mensaje real de la app: no vacíes la cola y avísale a Sam, porque es un error que hay que entender.

## 5. Dashboard `avisacorte` (CA-I05.3)

```bash
requiere ALB_SUFIJO CUENTA && cat > /tmp/dashboard.json <<EOF
{
  "widgets": [
    {
      "type": "metric", "x": 0, "y": 0, "width": 12, "height": 6,
      "properties": {
        "title": "ALB: latencia p95 (segundos)", "region": "us-east-1", "view": "timeSeries",
        "stat": "p95", "period": 60,
        "metrics": [["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", "${ALB_SUFIJO}"]],
        "annotations": { "horizontal": [{ "label": "Límite 1 s", "value": 1 }] }
      }
    },
    {
      "type": "metric", "x": 12, "y": 0, "width": 12, "height": 6,
      "properties": {
        "title": "ALB: peticiones y errores 5xx por minuto", "region": "us-east-1", "view": "timeSeries",
        "stat": "Sum", "period": 60,
        "metrics": [
          ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", "${ALB_SUFIJO}"],
          [".", "HTTPCode_Target_5XX_Count", ".", "."]
        ]
      }
    },
    {
      "type": "metric", "x": 0, "y": 6, "width": 12, "height": 6,
      "properties": {
        "title": "Servicio web: CPU y memoria (%)", "region": "us-east-1", "view": "timeSeries",
        "stat": "Average", "period": 60,
        "metrics": [
          ["AWS/ECS", "CPUUtilization", "ClusterName", "avisacorte", "ServiceName", "web"],
          [".", "MemoryUtilization", ".", ".", ".", "."]
        ],
        "annotations": { "horizontal": [{ "label": "Objetivo del autoscaling 60 %", "value": 60 }] }
      }
    },
    {
      "type": "metric", "x": 12, "y": 6, "width": 12, "height": 6,
      "properties": {
        "title": "Servicio web: tareas en ejecución", "region": "us-east-1", "view": "timeSeries",
        "stat": "Average", "period": 60,
        "metrics": [
          ["ECS/ContainerInsights", "RunningTaskCount", "ClusterName", "avisacorte", "ServiceName", "web"],
          [".", "DesiredTaskCount", ".", ".", ".", "."]
        ],
        "yAxis": { "left": { "min": 0, "max": 5 } }
      }
    },
    {
      "type": "metric", "x": 0, "y": 12, "width": 12, "height": 6,
      "properties": {
        "title": "Colas: mensajes visibles", "region": "us-east-1", "view": "timeSeries",
        "stat": "Maximum", "period": 300,
        "metrics": [
          ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", "avisacorte-avisos"],
          ["...", "avisacorte-avisos-dlq"]
        ]
      }
    },
    {
      "type": "metric", "x": 12, "y": 12, "width": 12, "height": 6,
      "properties": {
        "title": "Lambda notificador: invocaciones y errores", "region": "us-east-1", "view": "timeSeries",
        "stat": "Sum", "period": 300,
        "metrics": [
          ["AWS/Lambda", "Invocations", "FunctionName", "avisacorte-notificador"],
          [".", "Errors", ".", "."],
          [".", "Throttles", ".", "."]
        ]
      }
    },
    {
      "type": "alarm", "x": 0, "y": 18, "width": 24, "height": 3,
      "properties": {
        "title": "Alarmas de AvisaCorte",
        "alarms": [
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-alb-latencia-p95",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-alb-5xx",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-cola-antiguedad",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-dlq-mensajes",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-lambda-errores",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-lambda-throttles",
          "arn:aws:cloudwatch:us-east-1:${CUENTA}:alarm:avisacorte-ses-rebotes"
        ]
      }
    }
  ]
}
EOF
aws cloudwatch put-dashboard --dashboard-name avisacorte --dashboard-body file:///tmp/dashboard.json
```

Debe responder `"DashboardValidationMessages": []`. Si trae mensajes, el JSON quedó con un valor vacío: vuelve a correr el `source` y el bloque.

Los dashboards no admiten etiquetas. Se reconoce por el nombre `avisacorte`, igual que el resto del proyecto.

## 6. Verificar

1. **Suscripciones confirmadas:**

   ```bash
   aws sns list-subscriptions-by-topic --topic-arn "$TEMA_ALERTAS" \
     --query 'Subscriptions[].{Correo:Endpoint,Estado:SubscriptionArn}'
   ```

   Ninguna debe decir `PendingConfirmation`.
2. **Alarmas (CA-I05.2):**

   ```bash
   aws cloudwatch describe-alarms --alarm-name-prefix avisacorte- \
     --query 'MetricAlarms[].{Nombre:AlarmName,Estado:StateValue}' --output table
   ```

   Deben aparecer las 7. Estarán en `OK` o en `INSUFFICIENT_DATA`, que es normal sin tráfico. Ninguna debe estar en `ALARM`. Si `avisacorte-dlq-mensajes` lo está, revisa el paso 4.
3. **El aviso llega por correo.** Fuerza una alarma un momento:

   ```bash
   aws cloudwatch set-alarm-state --alarm-name avisacorte-dlq-mensajes \
     --state-value ALARM --state-reason "Prueba del aviso por correo (S5-02)"
   ```

   En uno o dos minutos, Sam y tú reciben un correo `ALARM: "avisacorte-dlq-mensajes"`. En la siguiente evaluación, unos 5 minutos después, la alarma vuelve sola a su estado real.
4. **Dashboard (CA-I05.3):** abre **CloudWatch → Dashboards → avisacorte**. Abre `https://cortes.femride-demo.com` unas cuantas veces y, en unos minutos, deben aparecer:
   - las peticiones y la latencia del ALB;
   - la CPU y la memoria del servicio;
   - 1 tarea en ejecución (Container Insights, unos 5 minutos después del paso 1).

   Las colas y la Lambda se ven en cero hasta que haya correos.
5. **CA-I05.4:**

   ```bash
   aws ecs describe-clusters --clusters avisacorte --include SETTINGS --query 'clusters[0].settings'
   ```

   Debe mostrar `enabled`. Anota en `ROADMAP.md`, dentro de S6-03, la fecha en que lo encendiste.
6. Marca S5-02 en `ROADMAP.md` y avísale a Sam.

## Qué no tocar

- No uses `enhanced` en Container Insights.
- No dejes Container Insights encendido después de la presentación: apagarlo es parte de S6-03 (`aws ecs update-cluster-settings --cluster avisacorte --settings name=containerInsights,value=disabled`).
- No borres las alarmas `TargetTracking-…` de S5-01: no son de esta guía, pero aparecen en la misma lista de CloudWatch.
- No suscribas al tema correos de otras personas sin preguntarles.
- No vacíes la DLQ si tiene mensajes reales (paso 4).
- Nada de Lightsail ni de otras regiones.

## Cómo se verá en Terraform

En `infra/terraform/app/`:
- `aws_sns_topic.alertas`, y un `aws_sns_topic_subscription` por correo. Cada correo hay que confirmarlo a mano, también con Terraform;
- un `aws_cloudwatch_metric_alarm` por alarma, con los mismos valores;
- `aws_cloudwatch_dashboard.avisacorte`, con el JSON en un `templatefile`;
- en `aws_ecs_cluster.avisacorte`, el bloque `setting { name = "containerInsights" … }`.
