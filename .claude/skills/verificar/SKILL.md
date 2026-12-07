---
name: verificar
description: Verifica una feature de AvisaCorte contra su spec y la constitución antes de abrir un pull request o de darla por terminada. Corre pruebas y lint, revisa la trazabilidad criterio → prueba y los invariantes, y pide una revisión independiente al subagente revisor-spec.
argument-hint: <F0N-nombre>
---

# Verificar

1. Corre `uv run pytest` y `uv run ruff check .`. Si algo falla, repórtalo y detente.
2. Trazabilidad: para cada `CA-NN.n` de la spec, busca pruebas que lo nombren (`grep -rn "ca_NN_n" tests/`). Arma una tabla `Criterio | Prueba | Estado`. Los criterios de verificación manual indican cómo y quién los verifica.
3. Invariantes: revisa `git diff main...HEAD` contra la sección 3 de la constitución. Como mínimo:
   - ningún envío de correo fuera de `lambda/notificador/`;
   - ningún `Scan` de DynamoDB en código de producción, salvo `Catalogo._leer` en `app/catalogo.py` (ADR-0006; mientras X-11 siga abierto, señálalo como pendiente de Carlos);
   - nombres de tablas, colas, rutas y variables iguales a `specs/02-arquitectura.md`;
   - ningún secreto, ID de cuenta ni correo real; correos enmascarados en los logs.
4. Delega al subagente `revisor-spec` la revisión independiente, con el ID de la feature y el rango del diff. Incluye su informe completo.
5. Veredicto: "Lista para PR" o "Falta: …". No marques nada como terminado si algo falla.
6. Si todo pasa, cambia el estado de la spec a "Implementada" y actualiza `ROADMAP.md`.
