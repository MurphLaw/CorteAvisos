---
name: hoja-de-ruta
description: Muestra y actualiza ROADMAP.md de AvisaCorte, la hoja de ruta del proyecto (qué falta esta semana, quién lo tiene, qué está bloqueado, qué se terminó). Úsala al empezar o cerrar una sesión de trabajo, cuando alguien pregunte por el avance o por lo que falta, o al descubrir trabajo nuevo.
argument-hint: [estado | cerrar <ID> | agregar <descripción> | resumen]
---

# Hoja de ruta

`ROADMAP.md` es la única hoja de ruta del proyecto: no hay Jira. Sam y Carlos la editan a mano y Claude la mantiene al día.

## Formato de cada tarea

No lo cambies: el hook de inicio de sesión lo lee.

    - [ ] **S2-04** · Carlos · Descripción en una línea · ref: specs/infra/I03-plataforma-de-la-app.md

- `- [x]` cuando está hecha. Una tarea descartada se tacha (`~~…~~`) y se explica el motivo; no se borra.
- `(bloqueada: …)` al final cuando espera algo.

## Acciones

- **estado** (por defecto): identifica la semana en foco (la primera con tareas sin marcar) y lista sus pendientes por persona, los bloqueos, el próximo hito y las tareas atrasadas de semanas anteriores.
- **cerrar `<ID>`**: antes de marcarla, comprueba la evidencia: pruebas verdes (`/verificar`) para tareas de código, o los criterios `CA-I0x` cumplidos para tareas de infraestructura. Luego márcala y agrega una línea en la bitácora con la fecha.
- **agregar `<descripción>`**: crea una línea en "Faltantes" con ID `X-nn`, responsable propuesto y una frase sobre por qué importa al objetivo final. No la agendes en una semana sin que una persona lo decida.
- **resumen**: hasta 10 líneas para el grupo (hecho, siguiente, bloqueos, riesgo de plazo).

## Reglas

- Si una tarea no se puede ligar a una spec o a un punto del objetivo final, va a "Faltantes", no a una semana.
- No cambies responsables ni fechas por tu cuenta; propónlo.
