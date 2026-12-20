# AvisaCorte — memoria del proyecto

## Norte

AvisaCorte avisa por correo a quien vive en Cali cuándo habrá un corte programado de agua o energía en su barrio, y le recuerda 12 horas antes. Es el prototipo funcional del proyecto final del curso Programación en la nube: se presenta en vivo en `https://cortes.femride-demo.com`, desplegado en AWS sobre ECS Fargate, con evidencia de escalabilidad (autoscaling bajo carga) y de monitoreo (CloudWatch).

Toda tarea debe acercar el proyecto a esa demo dentro del plazo (6 semanas) y del presupuesto (USD 35). Si algo no está en las specs, no se implementa: primero se propone el cambio de spec.

La constitución define lo que no se negocia:

@specs/00-constitucion.md

## Cómo trabajamos: desarrollo guiado por especificaciones (SDD)

1. `/especificar <feature>`: escribe o refina `specs/features/FNN-*/spec.md`, que dice qué hace la feature y por qué, con criterios de aceptación verificables. Sin código.
2. `/planificar <feature>`: a partir de una spec aprobada, escribe `plan.md` (cómo) y `tasks.md` (tareas pequeñas, cada una ligada a un criterio de aceptación).
3. `/implementar <feature> [tarea]`: una tarea a la vez; primero la prueba del criterio, después el código mínimo que la pasa.
4. `/verificar <feature>`: corre pruebas y lint, revisa trazabilidad criterio → prueba y delega una revisión al subagente `revisor-spec`.
5. `/hoja-de-ruta`: muestra y actualiza `ROADMAP.md` (avances, faltantes, bloqueos).

La spec manda sobre el código. Si discrepan, se corrige uno de los dos de forma explícita y se deja constancia; nunca en silencio.

## Mapa del repositorio

- `specs/00-constitucion.md`: objetivo, alcance, invariantes y definición de terminado.
- `specs/01-producto.md`: usuarios, historias, glosario.
- `specs/02-arquitectura.md`: servicios de AWS, flujos y contratos (rutas, mensajes, tablas, variables de entorno).
- `specs/features/`: una carpeta por feature de la app (F01–F04), cada una con `spec.md`, `plan.md` y `tasks.md`.
- `specs/infra/`: specs de infraestructura (I01–I05), casi todas a cargo de Carlos.
- `specs/decisiones/`: registros de decisión (ADR). Un cambio de arquitectura requiere un ADR.
- `ROADMAP.md`: hoja de ruta por semanas, con responsable y estado.
- `app/`: FastAPI (páginas, API y panel `/admin`). `lambda/notificador/`: fan-out y envío por SES.
- `infra/terraform/`: infraestructura como código. `infra/iam/`: usuario y políticas de Carlos.
- `tests/`: pruebas con pytest; AWS simulado con moto.

## Comandos

- `docker compose up`: app local con DynamoDB Local y una cola compatible con SQS. Los correos se imprimen en consola.
- `uv run pytest` y `uv run ruff check .`: pruebas y lint. Deben pasar antes de marcar una tarea como hecha.
- `terraform -chdir=infra/terraform/datos plan` y `terraform -chdir=infra/terraform/app plan`: se permiten (piden confirmación). `apply` y `destroy` los ejecuta una persona; Claude Code los tiene bloqueados en `.claude/settings.json`.

## Personas y responsabilidades

- **Sam**: código de la app y de la Lambda, pruebas, CI. Es dueño de la cuenta de AWS (root).
- **Carlos**: administración de AWS (consola y Terraform): IAM, dominio, SES, red, observabilidad. Está aprendiendo AWS. Cuando una tarea suya necesite la consola, deja pasos numerados y una línea que explique para qué sirve cada servicio.
- No des por hecho que un recurso de AWS existe. Revisa su spec en `specs/infra/` y su estado en `ROADMAP.md`. Si falta, dilo y señala la tarea de Carlos que lo crea.

## Reglas de trabajo

- Antes de escribir código, nombra la spec y el criterio de aceptación que atiendes (`F01 · CA-01.2`).
- Usa los nombres del glosario de `specs/01-producto.md` y los contratos de `specs/02-arquitectura.md` tal cual.
- Al terminar una tarea, márcala en `tasks.md` y en `ROADMAP.md`. Si descubres trabajo nuevo, agrégalo a "Faltantes" en `ROADMAP.md`; no lo hagas sin acordarlo.
- Nunca escribas secretos, llaves ni IDs de cuenta reales en el repositorio.
