---
name: especificar
description: Crea o refina la spec de una feature o de una pieza de infraestructura de AvisaCorte (qué hace y por qué, con criterios de aceptación verificables), antes de escribir código. Úsala cuando se pida una funcionalidad nueva, cambiar el comportamiento de una existente, o cuando una petición no esté cubierta por specs/.
argument-hint: <F0N-nombre | I0N-nombre | descripción de la feature>
---

# Especificar

Objetivo: dejar una spec que cualquier persona del equipo, o una sesión nueva de Claude, pueda implementar sin adivinar.

1. Lee `specs/00-constitucion.md` (objetivo final, alcance, invariantes) y `specs/01-producto.md` (usuarios, historias, glosario).
2. Ubica la spec:
   - Si existe `specs/features/<id>/spec.md` o `specs/infra/<id>.md`, refínala.
   - Si no existe, copia `specs/features/_plantilla/spec.md` en una carpeta nueva con el siguiente ID libre (F05, F06…).
3. Comprueba que la petición sirve a uno de los cinco puntos del objetivo final (constitución, sección 1). Si no sirve, dilo y propón dejarla en "Fuera de alcance" o en "Faltantes" de `ROADMAP.md`.
4. Escribe criterios de aceptación con el formato Dado / Cuando / Entonces, numerados `CA-NN.n`. Cada uno debe poder verificarse con una prueba automática. Si solo se puede verificar a mano (por ejemplo, en la consola de AWS), dilo y explica cómo.
5. No inventes lo que no sabes. Márcalo `[NECESITA ACLARACIÓN]` en "Preguntas abiertas" y haz al final de tu respuesta las preguntas que bloquean (máximo 3).
6. Usa los términos del glosario. Si la feature toca rutas, mensajes, tablas o variables de entorno, nómbralos y señala que `specs/02-arquitectura.md` debe actualizarse en `/planificar`.
7. Si la feature exige cambiar un invariante de la constitución, no lo cambies: propone un ADR con `specs/decisiones/_plantilla.md`.
8. Deja el estado en "Borrador" o "En revisión". Solo Sam (código) o Carlos (infraestructura) la pasan a "Aprobada".
9. Si la feature es nueva, agrégala a "Faltantes" en `ROADMAP.md`.

En esta etapa no escribas código ni Terraform.
