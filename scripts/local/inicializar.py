"""Crea las tablas locales de DynamoDB y carga el catálogo de barrios. Solo para APP_ENV=local.

En AWS las tablas las crea Terraform (I03); este script nunca debe tocar la cuenta real.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

from app.aws import cliente_dynamodb
from app.config import Settings

COLUMNAS = ["barrio_id", "codigo_oficial", "nombre", "comuna", "tipo"]
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
CODIGO_OFICIAL = re.compile(r"^[0-9]{4}$")
TIPOS = {"barrio", "sector"}


class ErrorCatalogo(Exception):
    """El CSV de barrios no cumple el formato de specs/02-arquitectura.md."""


def definiciones(settings: Settings) -> list[dict]:
    todos = {"Projection": {"ProjectionType": "ALL"}}
    return [
        {
            "TableName": settings.tabla_barrios,
            "KeySchema": [{"AttributeName": "barrio_id", "KeyType": "HASH"}],
            "AttributeDefinitions": [{"AttributeName": "barrio_id", "AttributeType": "S"}],
        },
        {
            "TableName": settings.tabla_suscripciones,
            "KeySchema": [
                {"AttributeName": "barrio_id", "KeyType": "HASH"},
                {"AttributeName": "email", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "barrio_id", "AttributeType": "S"},
                {"AttributeName": "email", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "por-email",
                    "KeySchema": [
                        {"AttributeName": "email", "KeyType": "HASH"},
                        {"AttributeName": "barrio_id", "KeyType": "RANGE"},
                    ],
                    **todos,
                }
            ],
        },
        {
            "TableName": settings.tabla_cortes,
            "KeySchema": [{"AttributeName": "corte_id", "KeyType": "HASH"}],
            "AttributeDefinitions": [
                {"AttributeName": "corte_id", "AttributeType": "S"},
                {"AttributeName": "mes", "AttributeType": "S"},
                {"AttributeName": "inicio", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "por-mes",
                    "KeySchema": [
                        {"AttributeName": "mes", "KeyType": "HASH"},
                        {"AttributeName": "inicio", "KeyType": "RANGE"},
                    ],
                    **todos,
                }
            ],
        },
    ]


def crear_tablas(dynamodb, settings: Settings) -> None:
    existentes = set(dynamodb.list_tables()["TableNames"])
    for definicion in definiciones(settings):
        if definicion["TableName"] in existentes:
            print(f"Ya existe {definicion['TableName']}")
            continue
        dynamodb.create_table(BillingMode="PAY_PER_REQUEST", **definicion)
        print(f"Creada {definicion['TableName']}")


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


def cargar_barrios(dynamodb, settings: Settings, barrios: list[dict[str, str]]) -> None:
    # put_item sobrescribe por barrio_id, así que repetir la carga no duplica.
    for barrio in barrios:
        dynamodb.put_item(
            TableName=settings.tabla_barrios, Item={c: {"S": barrio[c]} for c in COLUMNAS}
        )
    print(f"Cargados {len(barrios)} barrios en {settings.tabla_barrios}")


def inicializar(dynamodb, settings: Settings, ruta_csv: Path) -> None:
    barrios = leer_barrios(ruta_csv)
    crear_tablas(dynamodb, settings)
    cargar_barrios(dynamodb, settings, barrios)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help=f"Catálogo de barrios ({','.join(COLUMNAS)})")
    args = parser.parse_args(argv)
    settings = Settings()
    if settings.app_env != "local":
        sys.exit("Este script solo corre con APP_ENV=local; en AWS las tablas las crea I03.")
    try:
        inicializar(cliente_dynamodb(settings), settings, args.csv)
    except ErrorCatalogo as error:
        sys.exit(f"{args.csv}: {error}")


if __name__ == "__main__":
    main()
