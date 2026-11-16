# ADR-0004 · Infraestructura con Terraform

Estado: Propuesta (decidir en la semana 1) · Fecha: 2026-11-16 · Decide: Carlos, Sam

## Contexto

Carlos está aprendiendo AWS y conviene que vea cada servicio en la consola. A la vez, el escenario de costos B exige destruir y recrear el ALB y el servicio entre sesiones de trabajo, y la demo debe ser reproducible.

## Decisión propuesta

1. Los recursos de cuenta (usuario de Carlos, Budgets, identidad de SES, solicitud de producción) se hacen en consola, una sola vez, como parte del aprendizaje.
2. Los recursos de la app se definen en Terraform en `infra/terraform/`. Carlos explora cada servicio en la consola antes de escribirlo en Terraform, y revisa cada `plan` antes del `apply`.
3. Las tablas de DynamoDB y el parámetro de SSM van en un estado aparte, para que destruir el ALB y el servicio no borre datos.

## Alternativas

- Solo consola: más rápido al inicio, pero no reproducible y caro de apagar y encender.
- CloudFormation o CDK: válidas; Terraform se propone por ser más común y legible para quien empieza.

## Consecuencias

- Hay que crear el bucket de estado (I03, CA-I03.1) antes de cualquier otro recurso.
- Si el grupo elige consola, se actualizan la constitución (sección 7), I03 y la skill `infra-aws`.
