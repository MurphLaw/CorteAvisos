---
name: planificar
description: Convierte una spec aprobada de AvisaCorte en un plan técnico (plan.md) y una lista de tareas trazables (tasks.md), y las refleja en la hoja de ruta. Úsala después de /especificar y antes de implementar, o cuando haya que reordenar el trabajo de una feature.
argument-hint: <F0N-nombre>
---

# Planificar

1. Abre `specs/features/<id>/spec.md`. Si su estado no es "Aprobada", detente: muestra las preguntas abiertas y pide aprobación, o sugiere `/especificar`.
2. Lee la constitución, `specs/02-arquitectura.md` y las specs de infraestructura que la feature menciona.
3. Escribe `plan.md` a partir de `specs/features/_plantilla/plan.md`:
   - Enfoque en pocas frases, respetando los invariantes.
   - Tabla de cambios por módulo, cada fila con los criterios que atiende.
   - Contratos que se tocan. Si alguno cambia, actualiza `specs/02-arquitectura.md` en el mismo cambio.
   - Infraestructura necesaria: recurso, spec de infra y estado según `ROADMAP.md`. Lo que no exista bloquea la tarea que lo use.
   - Qué prueba cubre cada criterio y qué se simula (moto, adaptadores locales).
4. Escribe `tasks.md` a partir de la plantilla:
   - Tareas que quepan en una sesión corta, con ID `FNN-Tnn`, responsable y criterios.
   - Primero las pruebas de cada criterio, luego el código.
   - El trabajo de AWS es una tarea de Carlos con referencia a su spec `I0x`, no una tarea de código.
   - Bloqueos al final.
5. En `ROADMAP.md`, agrega o actualiza una línea por feature en la semana que corresponda, con referencia a `tasks.md`. No copies todas las tareas: la hoja de ruta lleva el nivel de feature y de infraestructura.
6. Responde con un resumen: número de tareas, bloqueos de infraestructura y preguntas pendientes.

No escribas código de producción en esta etapa.
