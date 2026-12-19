"""Carga datos/barrios.csv en la tabla avisacorte-barrios de AWS (F05).

Lo corre Carlos en AWS CloudShell, desde la raíz del repositorio:

    python3 scripts/cargar_barrios.py datos/barrios.csv

Solo usa la biblioteca estándar y boto3, con sintaxis de Python 3.9, para correr en CloudShell
sin instalar nada (CA-05.6). Nunca crea, cambia ni borra tablas: las crea Carlos en S2-04.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Callable, Optional

import boto3
from botocore.exceptions import ClientError

# Se corre como archivo, así que Python pone en sys.path la carpeta scripts/ y no la raíz del
# repositorio. Sin la raíz no se encuentra la validación compartida con el entorno local.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.datos.catalogo import COLUMNAS, ErrorCatalogo, leer_barrios  # noqa: E402

REGION = "us-east-1"  # Invariante 1: no depende de la configuración de la terminal (CA-05.7).
TABLA = "avisacorte-barrios"
LOTE = 25  # Máximo de BatchWriteItem.
REINTENTOS = 5
ESPERA_INICIAL = 0.5  # Segundos; se duplica en cada reintento.


def argumentos(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="Catálogo de barrios, por ejemplo datos/barrios.csv")
    parser.add_argument("--tabla", default=TABLA, help=f"Tabla de destino (por defecto {TABLA})")
    return parser.parse_args(argv)


def comprobar_tabla(dynamodb, tabla: str) -> None:
    """Termina si la tabla no existe. El script nunca crea tablas (CA-05.4)."""
    try:
        dynamodb.describe_table(TableName=tabla)
    except ClientError as error:
        if error.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        sys.exit(
            f"La tabla {tabla} no existe en {REGION}. Créala primero (S2-04, "
            "infra/consola/S2-04-tablas-y-clave.md); este script no crea tablas."
        )


def confirmar(entrada: Callable[[str], str]) -> bool:
    try:
        respuesta = entrada("Escribe cargar para continuar: ")
    except EOFError:
        return False
    return respuesta.strip() == "cargar"


def escribir(dynamodb, tabla: str, barrios: list[dict[str, str]]) -> int:
    """Escribe cada barrio por su barrio_id: repetir la carga no duplica (CA-05.5).

    DynamoDB puede devolver parte de un lote sin escribir (UnprocessedItems), por ejemplo si
    limita el ritmo. Se reintenta hasta REINTENTOS veces con espera creciente. Si aun así quedan
    barrios, se detiene ahí y devuelve cuántos faltaron, contando los lotes que no envió.
    """
    for inicio in range(0, len(barrios), LOTE):
        pendientes = [
            {"PutRequest": {"Item": {c: {"S": barrio[c]} for c in COLUMNAS}}}
            for barrio in barrios[inicio : inicio + LOTE]
        ]
        for intento in range(REINTENTOS + 1):
            if intento:
                time.sleep(ESPERA_INICIAL * 2 ** (intento - 1))
            respuesta = dynamodb.batch_write_item(RequestItems={tabla: pendientes})
            pendientes = respuesta.get("UnprocessedItems", {}).get(tabla, [])
            if not pendientes:
                break
        if pendientes:
            return len(pendientes) + max(0, len(barrios) - inicio - LOTE)
    return 0


def main(argv: Optional[list[str]] = None, entrada: Callable[[str], str] = input) -> None:
    args = argumentos(argv)
    # Todo el CSV se valida antes de conectarse a AWS: con un error no se escribe nada (CA-05.3).
    try:
        barrios = leer_barrios(args.csv)
    except ErrorCatalogo as error:
        sys.exit(f"{args.csv}: {error}")

    dynamodb = boto3.client("dynamodb", region_name=REGION)
    comprobar_tabla(dynamodb, args.tabla)

    print(f"Región: {REGION}")
    print(f"Tabla: {args.tabla}")
    print(f"CSV: {args.csv} ({len(barrios)} barrios)")
    if not confirmar(entrada):
        sys.exit("Cancelado: no se escribió nada.")

    faltantes = escribir(dynamodb, args.tabla, barrios)
    if faltantes:
        sys.exit(
            f"Faltaron {faltantes} de {len(barrios)} barrios por escribir en {args.tabla}. "
            "Correr el script otra vez es seguro: no duplica nada."
        )
    print(f"Cargados {len(barrios)} barrios en {args.tabla} ({REGION})")


if __name__ == "__main__":
    main()
