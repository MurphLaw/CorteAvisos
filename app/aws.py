"""Clientes de AWS. En local solo cambia el endpoint (DynamoDB Local, ElasticMQ)."""

import boto3

from app.config import Settings


def cliente_dynamodb(settings: Settings):
    return boto3.client(
        "dynamodb", region_name=settings.aws_region, endpoint_url=settings.dynamodb_endpoint
    )


def cliente_sqs(settings: Settings):
    return boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.sqs_endpoint)
