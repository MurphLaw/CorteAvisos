# AvisaCorte

Avisos por correo de los cortes programados de agua y energía en Cali, por barrio. Proyecto final del curso Programación en la nube, desplegado en AWS.

- Diseño completo: documento "Alertas de cortes de agua y luz en Cali — Diseño en AWS".
- Costos: hoja "Presupuesto AWS — AvisaCorte".
- Hoja de ruta y estado: [`ROADMAP.md`](ROADMAP.md).

## Cómo está organizado

Este repositorio sigue desarrollo guiado por especificaciones (SDD): primero se escribe qué debe hacer el sistema y cómo se verifica, y solo después el código.

| Ruta | Qué contiene |
| --- | --- |
| `CLAUDE.md` | Memoria del proyecto que Claude Code carga en cada sesión: norte, flujo de trabajo y reglas |
| `specs/00-constitucion.md` | Objetivo final, alcance, invariantes de arquitectura y definición de terminado |
| `specs/01-producto.md` | Usuarios, historias, glosario y criterios de éxito de la demo |
| `specs/02-arquitectura.md` | Componentes, flujos y contratos (rutas, mensajes, tablas, variables) |
| `specs/features/` | Specs de la app (F01–F04) y plantillas de spec, plan y tareas |
| `specs/infra/` | Specs de infraestructura (I01–I05) |
| `specs/decisiones/` | Registros de decisión (ADR) |
| `.claude/skills/` | Skills del flujo SDD para Claude Code |
| `.claude/agents/revisor-spec.md` | Subagente que revisa los cambios contra las specs |
| `.claude/settings.json` | Hook de inicio de sesión y permisos (Terraform y AWS CLI piden confirmación) |
| `scripts/claude/contexto-sesion.sh` | Inyecta el norte y lo pendiente de la hoja de ruta al iniciar cada sesión |
| `infra/iam/` | Usuario y políticas de Carlos |

## Primeros pasos

**Sam**

1. Sube este kit a un repositorio nuevo de GitHub, protege `main` y agrega a Carlos.
2. Sigue `infra/iam/README.md` para crear el usuario de Carlos.
3. Abre Claude Code en la raíz del repositorio y escribe `/hoja-de-ruta` para ver la semana 1.

**Carlos**

1. Entra a AWS con tu usuario y activa el MFA (`infra/iam/README.md`).
2. Clona el repositorio. Si usas Claude Code, la skill `infra-aws` te dará pasos de consola explicados para cada tarea.
3. Tus tareas tienen tu nombre en `ROADMAP.md`. Empieza por S1-03, S1-04 y S1-05.

## Flujo con Claude Code

| Comando | Cuándo |
| --- | --- |
| `/especificar F01-suscripcion` | Antes de construir algo nuevo o cambiar comportamiento |
| `/planificar F01-suscripcion` | Cuando la spec está aprobada |
| `/implementar F01-suscripcion` | Para la siguiente tarea de la feature |
| `/verificar F01-suscripcion` | Antes de abrir un pull request |
| `/hoja-de-ruta` | Al empezar o cerrar una sesión |

Al iniciar, reanudar o compactar una sesión, el hook recuerda el objetivo y muestra lo pendiente de la semana en foco. Así Claude no pierde de vista para qué se escribe cada línea.

## Desarrollo local

Se completa en la tarea S1-09 (esqueleto de la app):

```bash
docker compose up        # app + DynamoDB Local + ElasticMQ
uv run pytest            # pruebas
uv run ruff check .      # lint
```
