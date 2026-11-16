---
name: infra-aws
description: Reglas para trabajar la infraestructura AWS de AvisaCorte (Terraform en infra/terraform, IAM, Route 53, SES, ECS, ALB, CloudWatch) y para preparar pasos de consola para Carlos. Úsala siempre que una tarea cree, cambie o consulte recursos de AWS o archivos dentro de infra/.
---

# Infraestructura AWS de AvisaCorte

Contexto: la cuenta es de Sam y aloja también un proyecto en Lightsail que no se toca. Carlos administra la infraestructura del proyecto y está aprendiendo AWS. Sus permisos están en `infra/iam/` (ADR-0005).

## Reglas

1. Región `us-east-1`. Prefijo `avisacorte-` y etiquetas `proyecto=avisacorte` y `responsable=<sam|carlos>` en todo recurso.
2. Respeta los invariantes de la constitución: sin NAT Gateway, sin RDS, sin EC2, un solo ALB, roles en `/avisacorte/` con el límite `avisacorte-limite-permisos`.
3. Terraform (ADR-0004):
   - `infra/terraform/datos/`: tablas de DynamoDB y parámetro de SSM. Nunca se destruye.
   - `infra/terraform/app/`: ECR, SQS, Lambda, Scheduler, Cognito, ALB, ECS y CloudWatch. Puede destruirse entre sesiones.
   - Puedes correr `terraform fmt`, `validate` y `plan` (piden confirmación). `apply` y `destroy` los ejecuta una persona: explícale qué crea, cambia o destruye el plan y cuánto cuesta por hora lo que agrega, según la hoja "Presupuesto AWS — AvisaCorte".
4. Un recurso con cobro por hora que no esté en el presupuesto requiere un ADR antes de escribirse.
5. Nunca escribas IDs de cuenta, ARNs completos ni llaves. Usa `data "aws_caller_identity"`, variables y salidas.
6. El código de la app nunca crea infraestructura. Si un recurso que el código necesita no existe, señala la tarea de Carlos que lo crea (`I0x`) en `ROADMAP.md`.

## Cuando la tarea es de Carlos en la consola

Entrega una guía corta:

1. Para qué sirve el servicio, en una o dos frases.
2. Pasos numerados en la consola, con los nombres exactos del recurso y las etiquetas.
3. Cómo verificar el criterio `CA-I0x.n` correspondiente.
4. Qué no tocar (Lightsail, otros registros del dominio, otras regiones).
5. Cómo se verá luego en Terraform, si aplica.

## Al terminar

Actualiza el estado de los criterios en la spec de infraestructura y la línea correspondiente en `ROADMAP.md`.
