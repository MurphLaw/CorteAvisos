# F05 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-12-18

## Enfoque

La validación del CSV sale de `scripts/local/inicializar.py` y pasa tal cual a `scripts/datos/catalogo.py`, un módulo que solo usa la biblioteca estándar. `inicializar.py` la importa de allí, así que local y AWS aplican las mismas reglas (CA-05.3) y `tests/test_inicializar.py` sigue pasando sin cambios. El script nuevo, `scripts/cargar_barrios.py`, hace el trabajo en este orden: valida todo el CSV, comprueba que la tabla existe (`DescribeTable`), pide escribir `cargar` y escribe con `BatchWriteItem` en lotes de 25. Antes de la confirmación no escribe nada. Solo usa la biblioteca estándar y boto3, con sintaxis de Python 3.9, para que corra en CloudShell sin instalar nada. La región está fija en `us-east-1` (invariante 1). El script nunca llama a operaciones que crean, cambian o borran tablas.

El script se corre como `python3 scripts/cargar_barrios.py …` (CA-05.1), así que Python pone en `sys.path` la carpeta `scripts/` y no la raíz del repositorio. Por eso el script agrega la raíz (`Path(__file__).resolve().parents[1]`) a `sys.path` antes de importar `scripts.datos.catalogo`. Así el import funciona igual en CloudShell y en pytest, que ya tiene la raíz en `pythonpath`. Importar `datos.catalogo` no sirve: en pytest, `datos` es la carpeta del CSV, en la raíz.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `scripts/datos/catalogo.py` (nuevo) | `COLUMNAS`, `SLUG`, `CODIGO_OFICIAL`, `TIPOS`, `ErrorCatalogo` y `leer_barrios(ruta)`, movidos sin cambiar su comportamiento ni sus mensajes. Solo usa `csv`, `re` y `pathlib`. Sintaxis 3.9: nada de `X \| None`, `match` ni `zip(strict=)` | CA-05.3, CA-05.6 |
| `scripts/local/inicializar.py` | Borra esas definiciones y las importa de `scripts.datos.catalogo`. `ErrorCatalogo` y `leer_barrios` siguen disponibles desde `scripts.local.inicializar`, que es de donde los importan las pruebas existentes. Nada más cambia (fuera de alcance) | CA-05.3 |
| `scripts/cargar_barrios.py` (nuevo) | `main(argv=None, entrada=input)` con argparse: `csv` (posicional) y `--tabla` (por defecto `avisacorte-barrios`). Pasos: 1) `leer_barrios`; si lanza `ErrorCatalogo`, sale con `"<csv>: Fila N: motivo"` antes de crear el cliente. 2) `boto3.client("dynamodb", region_name="us-east-1")`. 3) `describe_table`; con `ResourceNotFoundException`, sale con "La tabla … no existe en us-east-1. Créala primero (S2-04)". 4) Muestra la región, la tabla y el número de barrios, y pide `Escribe cargar para continuar:`. La respuesta se compara con `cargar` sin los espacios de los extremos. Con otra respuesta, una vacía o un `EOFError`, sale con "Cancelado: no se escribió nada". 5) `escribir(dynamodb, tabla, barrios)`, que devuelve cuántos barrios faltaron, en lotes de 25, cada barrio como `PutRequest` con los cinco campos `S`. Reintenta los `UnprocessedItems` hasta 5 veces con espera creciente (0,5 s, 1 s, 2 s, 4 s, 8 s). Si un lote sigue incompleto, se detiene ahí, porque con DynamoDB limitando el ritmo no sirve mandar más lotes, y sale con "Faltaron N de M barrios por escribir en <tabla>. Correr el script otra vez es seguro: no duplica nada.". N cuenta lo que quedó sin escribir de ese lote más los lotes que no envió. 6) Imprime "Cargados N barrios en <tabla> (us-east-1)". Cada salida con error usa `sys.exit("<mensaje>")`, así que el código es 1 | CA-05.1, CA-05.2, CA-05.3, CA-05.4, CA-05.5, CA-05.7 |
| `pyproject.toml` | `[tool.ruff.per-file-target-version]` con `py39` para `scripts/cargar_barrios.py` y `scripts/datos/catalogo.py`. Así ruff no propone sintaxis de 3.10 o posterior (regla `UP`) y marca la que no exista en 3.9. `E402` se ignora solo en la línea del import que va después de ajustar `sys.path` (`# noqa: E402`) | CA-05.6 |
| `datos/README.md` | La validación vive en `scripts/datos/catalogo.py`, y en AWS el catálogo se carga con `scripts/cargar_barrios.py` | — |
| `README.md` | Una línea sobre la carga en AWS, que remite a la guía de S2-04 | — |
| `specs/02-arquitectura.md` | En "Tablas de DynamoDB", una nota: en AWS, `avisacorte-barrios` se llena con `scripts/cargar_barrios.py` (F05), que Carlos corre en CloudShell. La nota se agrega cuando el script exista (F05-T06) | — |
| `infra/consola/S2-04-tablas-y-clave.md` | En el paso 5: quitar el "espera a que Sam confirme", agregar la comprobación previa `python3 --version` y `python3 -c "import boto3"`, y explicar qué hacer con cada mensaje de error (tabla inexistente, fila inválida, faltantes) | CA-05.8 |

## Contratos usados

- Tabla `avisacorte-barrios`: clave `barrio_id` (S) y atributos `codigo_oficial`, `nombre`, `comuna` y `tipo`, todos `S`, con el mismo formato que en local (`02-arquitectura.md`, "Tablas de DynamoDB").
- Formato de `datos/barrios.csv` (`02-arquitectura.md`, "Desarrollo local"): el mismo encabezado y las mismas reglas.
- Región `us-east-1` (invariante 1).

No cambia ningún contrato. Solo se documenta el script en `02-arquitectura.md` (F05-T06).

## Infraestructura necesaria

| Recurso | Spec | Responsable | Estado (`ROADMAP.md`) | Bloquea |
| --- | --- | --- | --- | --- |
| Tabla `avisacorte-barrios` en us-east-1, on-demand | I03 (CA-I03.2), guía S2-04 paso 1 | Carlos | S2-04 pendiente | F05-T07 |
| Acceso de Carlos a la consola y a CloudShell con `dynamodb:DescribeTable` y `dynamodb:BatchWriteItem` (`PowerUserAccess`, ADR-0005) | I01 | Sam y Carlos | En la práctica existe: Carlos cerró S4-02 desde CloudShell. S1-02 y S1-03 siguen sin marcar en `ROADMAP.md` | — |
| Servicio web en ECS | I03, S4-01 | Carlos | S4-01 pendiente | F05-T08 (segunda parte de CA-05.8) |

Ninguna tarea de código (F05-T01 a F05-T06) necesita AWS: todas se prueban con moto. El repositorio es público (bitácora del 2026-12-14), así que en CloudShell se clona sin credenciales de GitHub.

## Pruebas

Todas en `tests/test_cargar_barrios.py` (`tests/test_catalogo.py` ya existe y prueba el catálogo en memoria de la app). DynamoDB se simula con moto (`mock_aws`). La respuesta del usuario se simula pasando `entrada` a `main`. El cliente se observa con un espía que envuelve el de moto (se reemplaza `boto3.client` en el módulo): registra las operaciones, el tamaño de cada lote y la región que se pidió. Los `UnprocessedItems` se simulan con un cliente falso, porque moto no los produce. Las esperas entre reintentos se registran sin dormir, reemplazando `time.sleep` en el módulo.

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-05.1 | `test_ca_05_1_carga_la_muestra_con_sus_cinco_campos` (cinco campos `S`, como en `test_inicializar.py`, y la última línea es "Cargados 3 barrios en avisacorte-barrios (us-east-1)"). `test_ca_05_1_carga_el_catalogo_real_en_lotes_de_25` (342 barrios iguales al CSV, lotes `[25] * 13 + [17]`) | moto, espía, `capsys` |
| CA-05.1 (reglas) | `test_ca_05_1_reintenta_los_no_procesados` (dos respuestas incompletas y luego todo: 3 llamadas, esperas de 0,5 y 1 s). `test_ca_05_1_cinco_reintentos_como_maximo` (catálogo real; el segundo lote sigue incompleto: 1 + 5 llamadas, 5 esperas, se detiene y faltan 296). `test_ca_05_1_faltantes_terminan_con_error` (`main` sale con "Faltaron 1 de 3 barrios", dice que correr otra vez es seguro y no imprime "Cargados") | cliente falso, `time.sleep` sin dormir |
| CA-05.2 | `test_ca_05_2_muestra_region_tabla_y_numero_antes_de_preguntar`. `test_ca_05_2_sin_cargar_no_escribe`, con respuestas `""`, `"si"`, `"CARGAR"`, `"cargar ahora"`, `"carga"` y `EOFError`: la tabla sigue vacía y el espía solo vio `describe_table`. `test_ca_05_2_acepta_cargar_con_espacios` (escribe los 3 barrios) | moto, espía |
| CA-05.3 | `test_ca_05_3_local_y_aws_comparten_la_validacion` (`inicializar`, `catalogo` y el script usan los mismos `leer_barrios`, `ErrorCatalogo` y `COLUMNAS`, comparados con `is`). `test_ca_05_3_csv_invalido_termina_con_fila_y_motivo`, con 8 casos (encabezado, repetido, `barrio_id` vacío, no slug, `codigo_oficial`, `nombre` o `comuna` vacíos, `tipo`): `SystemExit` con la ruta y el motivo, sin crear el cliente de AWS. `test_ca_05_3_corre_como_archivo_desde_cualquier_carpeta` (subproceso `python scripts/cargar_barrios.py` desde otra carpeta). Además, `tests/test_inicializar.py` pasa sin cambios | moto, subproceso |
| CA-05.4 | `test_ca_05_4_tabla_inexistente_pide_crearla` (`SystemExit` con "S2-04" y la tabla, `list_tables` sigue vacío, solo `describe_table`, no se preguntó nada). `test_ca_05_4_tabla_inexistente_con_otro_nombre` (con `--tabla`). `test_ca_05_4_solo_describe_y_escribe` (en una carga completa, el espía solo vio `describe_table` y `batch_write_item`) | moto, espía |
| CA-05.5 | `test_ca_05_5_dos_cargas_dejan_la_tabla_igual` (dos corridas; el `scan` da los mismos 3 barrios) | moto |
| CA-05.6 | `test_ca_05_6_solo_biblioteca_estandar_y_boto3`: recorre con `ast` los imports de los dos archivos; cada uno debe estar en `sys.stdlib_module_names`, ser `boto3`/`botocore` o ser `scripts.datos.catalogo`. `test_ca_05_6_sintaxis_de_python_3_9`: `ast.parse(..., feature_version=(3, 9))` y ninguna anotación con `\|`. Ruff revisa los dos archivos con `py39` | lectura de archivos |
| CA-05.7 | `test_ca_05_7_tabla_por_defecto`, `test_ca_05_7_tabla_con_opcion` y `test_ca_05_7_la_region_no_es_un_argumento` (argumentos; `--region` no existe). `test_ca_05_7_region_fija_aunque_la_terminal_diga_otra` (con `AWS_DEFAULT_REGION` y `AWS_REGION` en `sa-east-1` y una tabla con el mismo nombre en las dos regiones, solo se llena la de us-east-1, y el espía vio `region_name="us-east-1"`). `test_ca_05_7_carga_en_la_tabla_de_la_opcion` (`--tabla avisacorte-barrios-prueba`) | moto, espía |
| CA-05.8 | Verificación manual de Carlos en CloudShell (F05-T07) y, con el servicio web, del formulario (F05-T08). El resultado se anota en `tasks.md` | — |

## Riesgos

- **Python o boto3 de CloudShell distintos de lo esperado.** La spec supone Python 3.9 con boto3 instalado. La guía comprueba las dos cosas antes de correr el script. Si boto3 falta, el plan B es `pip3 install --user boto3`; avisarle a Sam, porque eso contradice el supuesto de CA-05.6. `ast.parse(feature_version=…)` no detecta todo (por ejemplo, argumentos nuevos de funciones de la biblioteca estándar). La prueba real es la corrida de F05-T07.
- **El ajuste de `sys.path`** es un detalle poco común. Queda con un comentario que explica por qué, y la prueba de CA-05.3 importa el script como módulo, igual que pytest.
- **Errores de credenciales o permisos** (`AccessDenied`, sin credenciales) salen con la traza de boto3: la spec no pide manejarlos. En CloudShell las credenciales son las de la sesión con MFA, así que no deberían aparecer.
- **Tabla en estado `CREATING`.** Si Carlos corre el script segundos después de crear la tabla, la escritura falla con la traza de boto3. La guía ya pide esperar a que esté **Active**.
- **Catálogo cargado con el servicio corriendo** (ADR-0006): la app no lo ve hasta reiniciar sus tareas. La guía y la spec piden cargarlo antes de S4-01.
