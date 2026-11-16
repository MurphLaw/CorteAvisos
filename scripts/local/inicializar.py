"""Crea las tablas locales de DynamoDB (specs/02-arquitectura.md). Solo para APP_ENV=local.

En AWS las tablas las crea Terraform (I03); este script nunca debe tocar la cuenta real.
"""

import argparse
import sys

from app.aws import cliente_dynamodb
from app.config import Settings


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


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    settings = Settings()
    if settings.app_env != "local":
        sys.exit("Este script solo corre con APP_ENV=local; en AWS las tablas las crea I03.")
    crear_tablas(cliente_dynamodb(settings), settings)


if __name__ == "__main__":
    main()
