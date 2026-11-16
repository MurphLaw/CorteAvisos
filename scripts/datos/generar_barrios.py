# /// script
# requires-python = ">=3.12"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Genera datos/barrios.csv a partir del listado Divipola de la IDESC.

Fuente: "Listado (.xlsx)" de https://www.cali.gov.co/planeacion/publicaciones/172941/datos-divipola-idesc/
(Acuerdo 0636 de 2026). Solo se usa la hoja "Urbano": corregimientos, veredas
y suelo de expansión quedan fuera del prototipo.

Uso (desde la raíz del repo):
    uv run scripts/datos/generar_barrios.py
    uv run scripts/datos/generar_barrios.py --entrada otro.xlsx --salida /tmp/barrios.csv

El script falla (código 1) si el archivo no cuadra con lo esperado, en vez de
generar un CSV incompleto.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parents[2]
ENTRADA_POR_DEFECTO = RAIZ / "datos" / "fuente" / "listado_barrios_veredas_sectores.xlsx"
SALIDA_POR_DEFECTO = RAIZ / "datos" / "barrios.csv"

HOJA = "Urbano"
COMUNAS_ESPERADAS = 22
COLUMNAS = ["barrio_id", "codigo_oficial", "nombre", "comuna", "tipo"]


class ErrorDeFuente(Exception):
    """El archivo de origen no tiene la forma esperada."""


@dataclass(frozen=True)
class Barrio:
    barrio_id: str
    codigo_oficial: str
    nombre: str
    comuna: int
    tipo: str

    def como_fila(self) -> dict[str, str | int]:
        return {
            "barrio_id": self.barrio_id,
            "codigo_oficial": self.codigo_oficial,
            "nombre": self.nombre,
            "comuna": self.comuna,
            "tipo": self.tipo,
        }


def slug(texto: str) -> str:
    """'San Fernando Viejo' -> 'san-fernando-viejo'; quita tildes y signos."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def limpiar(texto: object) -> str:
    return re.sub(r"\s+", " ", str(texto)).strip() if texto is not None else ""


def normalizar_codigo(valor: object) -> str:
    """El Excel trae '0101' como texto y 1001 como número: ambos quedan en 4 dígitos."""
    if isinstance(valor, (int, float)):
        return f"{int(valor):04d}"
    codigo = limpiar(valor)
    if not codigo.isdigit():
        raise ErrorDeFuente(f"código no numérico: {valor!r}")
    return codigo.zfill(4)


def numero_de_comuna(texto: str) -> int:
    coincidencia = re.fullmatch(r"Comuna\s+(\d+)", texto)
    if not coincidencia:
        raise ErrorDeFuente(f"comuna con formato inesperado: {texto!r}")
    return int(coincidencia.group(1))


def tipo_de(nombre: str) -> str:
    return "sector" if nombre.lower().startswith("sector ") else "barrio"


def leer_barrios(ruta: Path) -> list[Barrio]:
    libro = load_workbook(ruta, read_only=True, data_only=True)
    if HOJA not in libro.sheetnames:
        raise ErrorDeFuente(f"no existe la hoja {HOJA!r}; hojas: {libro.sheetnames}")
    filas = libro[HOJA].iter_rows(values_only=True)

    # Encabezado: la fila que contiene "Código" y "Barrio / Sector".
    for fila in filas:
        celdas = [limpiar(c).lower() for c in fila]
        if "código" in celdas and any(c.startswith("barrio") for c in celdas):
            i_comuna = celdas.index("comuna")
            i_codigo = celdas.index("código")
            i_nombre = next(i for i, c in enumerate(celdas) if c.startswith("barrio"))
            i_total = celdas.index("total")
            break
    else:
        raise ErrorDeFuente("no se encontró la fila de encabezado")

    barrios: list[tuple[str, str, int, str]] = []  # (codigo, nombre, comuna, tipo)
    totales_por_comuna: dict[int, int] = {}
    total_declarado: int | None = None
    comuna_actual: int | None = None

    for fila in filas:
        if all(c is None for c in fila):
            continue
        if limpiar(fila[0]).lower() == "total":
            total_declarado = int(fila[i_total])
            break
        if fila[i_comuna] is not None:  # la comuna solo aparece en su primera fila
            comuna_actual = numero_de_comuna(limpiar(fila[i_comuna]))
            totales_por_comuna[comuna_actual] = int(fila[i_total])
        if comuna_actual is None:
            raise ErrorDeFuente(f"fila sin comuna antes de la primera comuna: {fila}")

        codigo = normalizar_codigo(fila[i_codigo])
        nombre = limpiar(fila[i_nombre])
        if not nombre:
            raise ErrorDeFuente(f"barrio sin nombre, código {codigo}")
        if codigo[:2] != f"{comuna_actual:02d}":
            raise ErrorDeFuente(f"el código {codigo} no corresponde a la comuna {comuna_actual}")
        barrios.append((codigo, nombre, comuna_actual, tipo_de(nombre)))

    validar(barrios, totales_por_comuna, total_declarado)
    return asignar_ids(barrios)


def validar(
    barrios: list[tuple[str, str, int, str]],
    totales_por_comuna: dict[int, int],
    total_declarado: int | None,
) -> None:
    if total_declarado is None:
        raise ErrorDeFuente("no se encontró la fila 'Total'")
    if len(barrios) != total_declarado:
        raise ErrorDeFuente(
            f"se leyeron {len(barrios)} barrios y el archivo declara {total_declarado}"
        )

    comunas = sorted(totales_por_comuna)
    if comunas != list(range(1, COMUNAS_ESPERADAS + 1)):
        raise ErrorDeFuente(f"se esperaban las comunas 1 a {COMUNAS_ESPERADAS}; llegaron {comunas}")
    for comuna, declarado in totales_por_comuna.items():
        leidos = sum(1 for b in barrios if b[2] == comuna)
        if leidos != declarado:
            raise ErrorDeFuente(f"comuna {comuna}: {leidos} barrios leídos, {declarado} declarados")

    codigos = [b[0] for b in barrios]
    repetidos = {c for c in codigos if codigos.count(c) > 1}
    if repetidos:
        raise ErrorDeFuente(f"códigos repetidos: {sorted(repetidos)}")


def asignar_ids(barrios: list[tuple[str, str, int, str]]) -> list[Barrio]:
    """barrio_id = slug del nombre; si dos chocan, ambos llevan el sufijo de su comuna."""
    conteo: dict[str, int] = {}
    for _, nombre, _, _ in barrios:
        conteo[slug(nombre)] = conteo.get(slug(nombre), 0) + 1

    resultado = []
    for codigo, nombre, comuna, tipo in sorted(barrios):
        base = slug(nombre)
        barrio_id = base if conteo[base] == 1 else f"{base}-c{comuna}"
        resultado.append(Barrio(barrio_id, codigo, nombre, comuna, tipo))

    ids = [b.barrio_id for b in resultado]
    if len(ids) != len(set(ids)):
        raise ErrorDeFuente("quedaron barrio_id repetidos incluso con el sufijo de comuna")
    return resultado


def escribir_csv(barrios: list[Barrio], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(b.como_fila() for b in barrios)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--entrada", type=Path, default=ENTRADA_POR_DEFECTO)
    parser.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO)
    args = parser.parse_args(argv)

    try:
        barrios = leer_barrios(args.entrada)
    except ErrorDeFuente as error:
        print(f"Error en {args.entrada}: {error}", file=sys.stderr)
        return 1

    escribir_csv(barrios, args.salida)
    sectores = sum(1 for b in barrios if b.tipo == "sector")
    print(
        f"{len(barrios)} filas ({len(barrios) - sectores} barrios, {sectores} sectores) "
        f"en {COMUNAS_ESPERADAS} comunas -> {args.salida}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
