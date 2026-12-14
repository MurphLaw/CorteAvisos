# F05 · Carga del catálogo de barrios en AWS

Estado: Aprobada (Sam, 2026-12-14) · Responsable: Sam (script), Carlos (ejecución) · Historias: HU-01 (habilitadora) · Tarea: S2-04, cierra X-10

## Para qué sirve

La app lee los barrios de la tabla `avisacorte-barrios` (F01, CA-01.14). En local la llena `scripts/local/inicializar.py`, que se niega a correr fuera de `APP_ENV=local` por diseño. En AWS la tabla está vacía hasta que alguien cargue `datos/barrios.csv`, y sin barrios no hay formulario de suscripción ni panel de cortes. Cubre el punto 1 del objetivo final (suscripción) y es requisito de los puntos 2 y 3.

## Alcance

- Dentro:
  - Un script, `scripts/cargar_barrios.py`, que Carlos corre en AWS CloudShell para cargar el CSV en la tabla real.
  - Mover la validación del CSV a un módulo sin dependencias de la app, `scripts/datos/catalogo.py`, que usan tanto el script nuevo como `scripts/local/inicializar.py`.
- Fuera:
  - Crear tablas: las crea Carlos en S2-04 (consola).
  - Borrar de la tabla barrios que ya no estén en el CSV. Si el catálogo pierde un barrio, se borra a mano.
  - Correr el script desde GitHub Actions o en el despliegue.
  - Cambiar `scripts/local/inicializar.py` más allá de importar la validación desde su nuevo lugar.

## Criterios de aceptación

- **CA-05.1** Dado un CSV válido y la tabla `avisacorte-barrios` existente, cuando se corre `python3 scripts/cargar_barrios.py datos/barrios.csv` y se confirma, entonces cada barrio queda en la tabla con `barrio_id`, `codigo_oficial`, `nombre`, `comuna` y `tipo` (mismo formato que en local, `02-arquitectura.md`), y el script termina diciendo cuántos barrios cargó.
- **CA-05.2** Antes de escribir, el script muestra la región, la tabla y el número de barrios del CSV, y pide escribir `cargar`. Con cualquier otra respuesta, o sin respuesta, termina sin escribir nada.
- **CA-05.3** Dado un CSV que no cumple el formato (encabezado, slug, repetidos, `codigo_oficial`, `nombre` o `comuna` vacíos, `tipo`), cuando se corre el script, entonces termina con el número de fila y el motivo, sin pedir confirmación ni escribir nada. Las reglas son las mismas de `scripts/local/inicializar.py`, y las dos comparten el mismo código.
- **CA-05.4** Dado que la tabla no existe, el script termina con un mensaje que dice crearla primero (S2-04), sin escribir nada. El script nunca crea, cambia ni borra tablas.
- **CA-05.5** Correr el script dos veces con el mismo CSV deja la tabla igual: cada barrio se escribe por su `barrio_id` y no se duplica.
- **CA-05.6** El script y `scripts/datos/catalogo.py` solo importan la biblioteca estándar y `boto3`/`botocore`, y su sintaxis es compatible con Python 3.9, para correr en CloudShell sin instalar nada. Se verifica con una prueba que recorre sus imports y analiza su sintaxis con la versión 3.9.
- **CA-05.7** La región es siempre `us-east-1` (invariante 1), aunque la terminal tenga otra configurada. La tabla por defecto es `avisacorte-barrios` y se puede cambiar con `--tabla`.
- **CA-05.8** **Verificación manual** en CloudShell (Carlos, S2-04): la carga del catálogo real deja 342 barrios en `avisacorte-barrios`. Cuando el servicio web exista (S4-01), su formulario muestra los 342 barrios por comuna.

## Reglas y validaciones

- Escribe con `BatchWriteItem` en grupos de 25, y reintenta los `UnprocessedItems` hasta 5 veces; si siguen sin escribirse, termina con error y dice cuántos faltaron (correr otra vez es seguro, CA-05.5).
- La app lee el catálogo una sola vez por proceso (ADR-0006). Si se carga o se cambia con el servicio web corriendo, las tareas de ECS no lo ven hasta reiniciarse. Por eso la carga va antes de crear el servicio (S4-01), o se fuerza un despliegue nuevo después.
- Los nombres de tabla, columnas y formato son los de `specs/02-arquitectura.md`.
- No hay secretos ni datos personales: el catálogo es público (Divipola).

## Dependencias

- S2-04 (Carlos): tabla `avisacorte-barrios` creada en la consola.
- Permisos de Carlos: `dynamodb:DescribeTable` y `dynamodb:BatchWriteItem` (los tiene con `PowerUserAccess`).
- Al planificar: comprobar que `tests/test_inicializar.py` sigue pasando sin cambios de comportamiento tras mover la validación.

## Preguntas abiertas

Ninguna. Decisión de Sam (2026-12-14): un script de carga para `prod` en vez de `aws_dynamodb_table_item` en Terraform o comandos sueltos en la guía (X-10).
