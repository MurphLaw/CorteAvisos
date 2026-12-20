# Datos

## `barrios.csv`: catálogo de barrios de Cali

Es la semilla de la tabla `avisacorte-barrios`. No se edita a mano: se regenera con el script.

```bash
uv run scripts/datos/generar_barrios.py
```

| Columna | Ejemplo | Qué es |
| --- | --- | --- |
| `barrio_id` | `san-fernando-viejo` | Slug del nombre: minúsculas, sin tildes, con guiones. Es la llave de la tabla y el valor de `?barrio=` en la web. Si dos nombres chocan, ambos llevan el sufijo de comuna (`-c15`); hoy no hay choques. |
| `codigo_oficial` | `1910` | Código Divipola de cuatro dígitos. Los dos primeros son la comuna. No cambia aunque cambie el nombre. |
| `nombre` | `San Fernando Viejo` | Nombre oficial, tal como viene en la fuente. |
| `comuna` | `19` | Número de comuna (1 a 22). |
| `tipo` | `barrio` | `sector` si el nombre oficial empieza por "Sector"; si no, `barrio`. |

Todas las columnas son obligatorias. La validación vive en `scripts/datos/catalogo.py` y la usan los dos scripts de carga: `scripts/local/inicializar.py` (en `docker compose`) y `scripts/cargar_barrios.py` (en AWS, F05). Los dos rechazan el archivo completo si una fila tiene un campo vacío o inválido, e indican la fila.

En AWS, Carlos carga el catálogo en `avisacorte-barrios` desde CloudShell (paso 5 de `infra/consola/S2-04-tablas-y-clave.md`). Si `barrios.csv` cambia, se carga otra vez con el mismo script: no duplica nada, pero tampoco borra los barrios que ya no estén en el CSV (eso se hace a mano). La app lee el catálogo una sola vez al arrancar (ADR-0006): si el servicio web ya está corriendo, no ve los cambios hasta que sus tareas de ECS se reinicien, así que después de recargar hay que forzar un despliegue nuevo (Sam).

El archivo tiene 342 filas (324 barrios y 18 sectores) en 22 comunas. Está en UTF-8, sin BOM y con saltos de línea LF. Si Excel en Windows muestra mal las tildes, ábrelo con *Datos → Desde texto/CSV* en lugar de doble clic.

## Fuente

- **Archivo:** `fuente/listado_barrios_veredas_sectores.xlsx`, hoja "Urbano" ("Listado (.xlsx)", publicado el 26/06/2026).
- **Publicado por:** Departamento Administrativo de Planeación Municipal, Alcaldía de Santiago de Cali, en la IDESC: [Datos Divipola IDESC](https://www.cali.gov.co/planeacion/publicaciones/172941/datos-divipola-idesc/).
- **Norma:** Acuerdo 0636 de 2026 (Divipola).
- **Uso:** la página no indica una licencia para este archivo; aplican los términos de uso del sitio de la IDESC. Citar la fuente en la presentación y en el pie de la web.

## Fuera del prototipo

El script ignora dos hojas de la fuente: "Rural" (corregimientos y veredas) y "Suelo Expansión" (por ejemplo Ciudad Meléndez, El Guayabal y Las Vegas). Incluirlas implica cambiar la spec primero.

## Si la Alcaldía publica una versión nueva

1. Reemplaza el `.xlsx` en `fuente/`.
2. Corre el script. Si la estructura cambió, falla con un mensaje en lugar de generar un CSV incompleto.
3. Revisa el `git diff` de `barrios.csv`. Si desaparece un `barrio_id` que ya tiene suscripciones, hay que migrarlas.
4. Cuando el cambio esté en `main`, Carlos carga el catálogo nuevo en AWS (paso 5 de `infra/consola/S2-04-tablas-y-clave.md`) y, si el servicio web ya está corriendo, Sam fuerza un despliegue nuevo para que la app lo lea.
