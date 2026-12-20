# F05 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F05-T01** · Sam · CA-05.3, CA-05.6 · Pruebas de que `scripts.local.inicializar` y `scripts.datos.catalogo` comparten `leer_barrios` y `ErrorCatalogo`, y de la compatibilidad (imports y sintaxis 3.9) de `catalogo.py`. Luego se mueve la validación a `scripts/datos/catalogo.py`, se importa desde `inicializar.py` y se agrega `per-file-target-version = py39` en `pyproject.toml`. `tests/test_inicializar.py` y `tests/test_catalogo.py` pasan sin cambios
- [x] **F05-T02** · Sam · CA-05.3, CA-05.6, CA-05.7 · Pruebas: un CSV inválido termina con la fila y el motivo, sin preguntar nada ni crear el cliente; tabla por defecto y `--tabla`; el script entra en la prueba de compatibilidad. Luego el esqueleto de `scripts/cargar_barrios.py`: argumentos, ajuste de `sys.path`, import de `catalogo` y lectura del CSV
- [x] **F05-T03** · Sam · CA-05.4, CA-05.2 · Pruebas: tabla inexistente (mensaje con S2-04, no crea nada, no pregunta); la región, la tabla y el número salen antes de la pregunta; con cualquier respuesta distinta de `cargar`, una vacía o EOF, no se escribe nada. Luego `describe_table` y la confirmación
- [x] **F05-T04** · Sam · CA-05.1, CA-05.4, CA-05.5, CA-05.7 · Pruebas: carga de la muestra y del catálogo real (342, lotes de 25 como máximo) con sus cinco campos y el mensaje final; dos corridas dejan la tabla igual; región fija con otra en la terminal; solo `describe_table` y `batch_write_item`. Luego la escritura por lotes con `BatchWriteItem`
- [x] **F05-T05** · Sam · CA-05.1 (reglas) · Pruebas con un cliente falso: los `UnprocessedItems` se reintentan con espera y se escriben; si siguen sin escribirse tras 5 reintentos, el script termina diciendo cuántos faltaron. Luego los reintentos
- [x] **F05-T06** · Sam · CA-05.8 (preparación) · Documentación: `datos/README.md`, `README.md`, una nota en "Tablas de DynamoDB" de `specs/02-arquitectura.md` y el paso 5 de `infra/consola/S2-04-tablas-y-clave.md` (quitar el "espera", comprobar `python3` y `boto3`, qué hacer con cada error)
- [x] **F05-T07** · Carlos · (infra) CA-05.8 · Cargar el catálogo real en CloudShell (paso 5 de la guía de S2-04) y verificar 342 barrios en `avisacorte-barrios` (paso 6.3). Anotar aquí el resultado y la versión de Python de CloudShell → ver I03 y S2-04. Hecha el 2026-12-20: Carlos validó la carga con la guía de S2-04 (paso 6.3); falta anotar la versión de Python
- [x] **F05-T08** · Sam y Carlos · CA-05.8 · Con el servicio web en marcha, el formulario de `https://cortes.femride-demo.com` muestra los 342 barrios agrupados por comuna. Anotar aquí el resultado. Hecha el 2026-12-20: `https://cortes.femride-demo.com/` responde 200, con 342 casillas de barrio en el formulario y 22 comunas (`optgroup`) en el selector

Bloqueos:

- ~~F05-T07 necesita la tabla `avisacorte-barrios` (S2-04) y que el script esté en `main`.~~ Resuelto el 2026-12-20.
- ~~F05-T08 necesita el servicio web (S4-01) y su despliegue (S4-03).~~ Resuelto el 2026-12-20. Si el catálogo se carga después de crear el servicio, hay que forzar un despliegue nuevo (ADR-0006).
