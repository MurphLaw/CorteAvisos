# S5-01 · Autoscaling del servicio `web`

Para: Carlos · Spec: `specs/infra/I05-observabilidad-y-escala.md` (CA-I05.1) · Tarea: S5-01 · Tiempo estimado: 20 minutos, más la prueba opcional

> **Si CloudShell se reinicia,** vuelve a correr `cd ~/avisacorte && source infra/consola/S4-01-variables.sh` antes de seguir. Si un paso empieza con `requiere …` e imprime `Falta …`, el comando no se ejecuta: corrige primero lo que falta.

## Para qué sirve

- **Application Auto Scaling** cambia solo el número de tareas del servicio `web` según la carga. Es el punto 4 del objetivo final: en la demo, el servicio pasa de 1 a 3 o más tareas bajo la prueba de carga (S5-03).
- La política es de **seguimiento de objetivo** (*target tracking*): AWS intenta mantener el promedio de CPU de las tareas cerca del 60 %. Si sube, agrega tareas; si baja, las quita. Nunca baja de 1 ni pasa de 4.
- El **enfriamiento** (*cooldown*) es la espera entre un cambio y el siguiente: 60 segundos para subir, para reaccionar rápido, y 300 para bajar, para no quitar tareas en cuanto la carga dé un respiro.
- Para decidir, AWS crea solo dos alarmas de CloudWatch, `TargetTracking-service/avisacorte/web-AlarmHigh-…` y `…-AlarmLow-…`. **No las borres ni las edites**: son parte de la política.

Costo: el autoscaling no cobra. Cada tarea extra cuesta lo mismo que la primera, unos USD 0,01 por hora, solo mientras existe. Las dos alarmas automáticas cuestan unos USD 0,20 al mes.

## Antes de empezar

1. Entra con MFA, en **N. Virginia (us-east-1)**.
2. El servicio `web` tiene que estar corriendo (S4-01).
3. El pipeline no choca con el autoscaling: `scripts/desplegar_web.py` solo cambia la definición de tarea, nunca el número de tareas.

## 1. Registrar el servicio como escalable (1 a 4 tareas)

```bash
cd ~/avisacorte && git pull
source infra/consola/S4-01-variables.sh
aws application-autoscaling register-scalable-target \
  --service-namespace ecs \
  --resource-id service/avisacorte/web \
  --scalable-dimension ecs:service:DesiredCount \
  --min-capacity 1 --max-capacity 4 \
  --tags proyecto=avisacorte,responsable=carlos
```

La primera vez, AWS crea el rol vinculado `AWSServiceRoleForApplicationAutoScaling_ECSService`. Si responde que no puede crearlo, avísale a Sam.

## 2. Política de CPU al 60 %

```bash
cat > /tmp/politica-cpu.json <<'EOF'
{
  "TargetValue": 60.0,
  "PredefinedMetricSpecification": {
    "PredefinedMetricType": "ECSServiceAverageCPUUtilization"
  },
  "ScaleOutCooldown": 60,
  "ScaleInCooldown": 300,
  "DisableScaleIn": false
}
EOF
aws application-autoscaling put-scaling-policy \
  --service-namespace ecs \
  --resource-id service/avisacorte/web \
  --scalable-dimension ecs:service:DesiredCount \
  --policy-name avisacorte-web-cpu \
  --policy-type TargetTrackingScaling \
  --target-tracking-scaling-policy-configuration file:///tmp/politica-cpu.json \
  --query 'Alarms[].AlarmName'
```

Debe mostrar las dos alarmas `TargetTracking-…` que acaba de crear.

## 3. Verificar (CA-I05.1)

```bash
aws application-autoscaling describe-scalable-targets --service-namespace ecs \
  --resource-ids service/avisacorte/web \
  --query 'ScalableTargets[0].{Minimo:MinCapacity,Maximo:MaxCapacity}'
aws application-autoscaling describe-scaling-policies --service-namespace ecs \
  --resource-id service/avisacorte/web \
  --query 'ScalingPolicies[0].{Nombre:PolicyName,Metrica:TargetTrackingScalingPolicyConfiguration.PredefinedMetricSpecification.PredefinedMetricType,Objetivo:TargetTrackingScalingPolicyConfiguration.TargetValue,Subir:TargetTrackingScalingPolicyConfiguration.ScaleOutCooldown,Bajar:TargetTrackingScalingPolicyConfiguration.ScaleInCooldown}'
```

Debe mostrar:
- mínimo `1` y máximo `4`;
- la política `avisacorte-web-cpu`, con `ECSServiceAverageCPUUtilization`, `60.0`, `60` y `300`.

En la consola: **ECS → Clusters → avisacorte → Services → web → pestaña Service auto scaling**.

## 4. Prueba rápida, opcional

La prueba oficial es la de Locust en S5-03 (Sam). Esta solo sirve para ver que la política reacciona. Desde CloudShell, unos 5 minutos de peticiones a la página de inicio:

```bash
timeout 300 bash -c 'while true; do
  seq 1 200 | xargs -P 25 -I{} curl -s -o /dev/null https://cortes.femride-demo.com/
done'
```

Mientras corre, en otra pestaña de CloudShell:

```bash
watch -n 30 "aws ecs describe-services --cluster avisacorte --services web \
  --query 'services[0].{Deseadas:desiredCount,Corriendo:runningCount}' --output table"
```

- Si la CPU pasa del 60 % unos minutos, `Deseadas` sube a 2 o más. Si no sube, la carga de CloudShell no alcanza: no pasa nada, la prueba de verdad es la de S5-03.
- Al terminar, el servicio vuelve a 1 tarea solo, pero tarda: la alarma de bajada espera unos 15 minutos de CPU baja, más el enfriamiento de 300 s.
- Cada petición a `/` hace 3 consultas a DynamoDB. 5 minutos de esta prueba cuestan centavos.

## 5. Al terminar

Marca S5-01 en `ROADMAP.md` y avísale a Sam: la prueba de carga de S5-03 ya puede mostrar el escalado.

## Qué no tocar

- No borres ni edites las alarmas `TargetTracking-…`: sin ellas la política deja de funcionar.
- No cambies a mano el número de tareas del servicio mientras el autoscaling esté activo: lo vuelve a ajustar en el siguiente ciclo.
- No subas el máximo de 4 sin cambiar CA-I05.1: cada tarea cuesta, y 4 alcanza para la demo.
- Nada de Lightsail ni de otras regiones.

## Cómo se verá en Terraform

En `infra/terraform/app/`:
- `aws_appautoscaling_target.web`, con `min_capacity = 1`, `max_capacity = 4`, `resource_id = "service/avisacorte/web"` y `scalable_dimension = "ecs:service:DesiredCount"`;
- `aws_appautoscaling_policy.web_cpu`, de tipo `TargetTrackingScaling`, con el bloque `target_tracking_scaling_policy_configuration`.

Con autoscaling, `aws_ecs_service.web` debe llevar `ignore_changes = [desired_count]`.
