---
name: implementar
description: Implementa la siguiente tarea pendiente (o la indicada) de una feature de AvisaCorte siguiendo su spec y su plan, con la prueba del criterio primero, y marca el avance en tasks.md y ROADMAP.md. Úsala para escribir o cambiar código de la app (app/) o de la Lambda (lambda/).
argument-hint: <F0N-nombre> [FNN-Tnn]
---

# Implementar

## Antes de tocar código

1. Lee `spec.md`, `plan.md` y `tasks.md` de la feature. Si no hay plan, detente y sugiere `/planificar`.
2. Elige la primera tarea sin marcar cuyo bloqueo esté resuelto, o la indicada.
3. Di en una línea: tarea, criterios que atiende y archivos que vas a tocar.
4. Si la tarea necesita un recurso de AWS que todavía no existe, trabaja contra los adaptadores locales (DynamoDB Local, ElasticMQ, log en lugar de SES o Scheduler) y deja anotado el bloqueo en `tasks.md`.

## Ciclo

5. Escribe primero la prueba que nombra el criterio (`def test_ca_01_2_rechaza_barrio_inexistente():`). Córrela y confirma que falla por la razón esperada.
6. Implementa lo mínimo para que pase, con los nombres del glosario y los contratos de `specs/02-arquitectura.md`.
7. Corre `uv run pytest` y `uv run ruff check .` hasta que pasen.
8. Revisa tu propio cambio: ¿agregaste rutas, campos, dependencias o comportamiento que la spec no pide? Si hizo falta algo, detente y propón el cambio de spec en lugar de dejarlo implementado.

## Cierre

9. Marca la tarea en `tasks.md` y, si aparece, en `ROADMAP.md`.
10. Propón el mensaje de commit (`F01-T03: valida barrios contra el catálogo`) y la siguiente tarea.

## Nunca

- Aplicar Terraform ni crear recursos de AWS desde el código de la app.
- Cambiar la constitución, ni desactivar o saltar pruebas para que pasen.
- Escribir secretos, IDs de cuenta o correos reales en el código o en las pruebas.
- Enviar correos fuera de `lambda/notificador/`.
