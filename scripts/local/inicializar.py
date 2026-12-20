"""Crea las tablas locales de DynamoDB y carga el catálogo de barrios. Solo para APP_ENV=local.

En AWS las tablas las crea Carlos en la consola (S2-04) y el catálogo se carga con
scripts/cargar_barrios.py (F05); este script nunca debe tocar la cuenta real.
"""

import argparse
import sys
from pathlib import Path

from app.aws import cliente_dynamodb
from app.config import Settings
from scripts.datos.catalogo import COLUMNAS, ErrorCatalogo, leer_barrios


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
        sys.exit(
            "Este script solo corre con APP_ENV=local. En AWS las tablas se crean en la consola "
            "(S2-04) y el catálogo se carga con scripts/cargar_barrios.py (F05)."
        )
    try:
        inicializar(cliente_dynamodb(settings), settings, args.csv)
    except ErrorCatalogo as error:
        sys.exit(f"{args.csv}: {error}")


if __name__ == "__main__":
    main()
