"""Validación de datos/barrios.csv, compartida por la carga local y la de AWS (F05, CA-05.3).

La usan scripts/local/inicializar.py y scripts/cargar_barrios.py. Corre también en AWS CloudShell,
así que solo importa la biblioteca estándar y su sintaxis es de Python 3.9 (CA-05.6).
"""

import csv
import re
from pathlib import Path

COLUMNAS = ["barrio_id", "codigo_oficial", "nombre", "comuna", "tipo"]
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
CODIGO_OFICIAL = re.compile(r"^[0-9]{4}$")
TIPOS = {"barrio", "sector"}


class ErrorCatalogo(Exception):
    """El CSV de barrios no cumple el formato de specs/02-arquitectura.md."""


def leer_barrios(ruta: Path) -> list[dict[str, str]]:
    """Lee y valida todo el CSV antes de devolver algo; si una fila falla, no se carga nada."""
    # utf-8-sig tolera el BOM que agrega Excel al guardar como CSV UTF-8.
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if lector.fieldnames != COLUMNAS:
            raise ErrorCatalogo(f"El encabezado debe ser {','.join(COLUMNAS)}")
        barrios, vistos = [], set()
        # La fila 1 es el encabezado.
        for numero, fila in enumerate(lector, start=2):
            barrio = {c: (fila[c] or "").strip() for c in COLUMNAS}
            barrio_id = barrio["barrio_id"]
            if not barrio_id:
                raise ErrorCatalogo(f"Fila {numero}: barrio_id vacío")
            if not SLUG.match(barrio_id):
                raise ErrorCatalogo(f"Fila {numero}: barrio_id '{barrio_id}' no es un slug")
            if barrio_id in vistos:
                raise ErrorCatalogo(f"Fila {numero}: barrio_id '{barrio_id}' repetido")
            if not CODIGO_OFICIAL.match(barrio["codigo_oficial"]):
                raise ErrorCatalogo(
                    f"Fila {numero}: codigo_oficial '{barrio['codigo_oficial']}' no tiene 4 dígitos"
                )
            # El formulario muestra el nombre y agrupa por comuna (CA-01.16).
            for campo in ("nombre", "comuna"):
                if not barrio[campo]:
                    raise ErrorCatalogo(f"Fila {numero}: {campo} vacío")
            if barrio["tipo"] not in TIPOS:
                raise ErrorCatalogo(
                    f"Fila {numero}: tipo '{barrio['tipo']}' no es barrio ni sector"
                )
            vistos.add(barrio_id)
            barrios.append(barrio)
    return barrios
