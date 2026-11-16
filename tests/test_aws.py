import pytest

from app.aws import cliente_dynamodb, cliente_sqs
from app.config import Settings

PROD = {
    "app_env": "prod",
    "cola_avisos_url": "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
    "scheduler_rol_arn": "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler",
    "param_clave_tokens": "/avisacorte/clave-tokens",
    "url_publica": "https://cortes.tu-dominio.com",
}


def test_ca_00_7_clientes_usan_endpoint_si_existe():
    """CA-00.7: con DYNAMODB_ENDPOINT y SQS_ENDPOINT definidos, los clientes los usan."""
    settings = Settings(
        dynamodb_endpoint="http://dynamodb:8000", sqs_endpoint="http://elasticmq:9324"
    )

    assert cliente_dynamodb(settings).meta.endpoint_url == "http://dynamodb:8000"
    assert cliente_sqs(settings).meta.endpoint_url == "http://elasticmq:9324"


@pytest.mark.parametrize(
    ("fabrica", "servicio"), [(cliente_dynamodb, "dynamodb"), (cliente_sqs, "sqs")]
)
def test_ca_00_7_clientes_usan_region_sin_endpoint(fabrica, servicio):
    """CA-00.7: sin endpoint definido, los clientes usan el endpoint de AWS en AWS_REGION."""
    settings = Settings(**PROD, aws_region="us-east-1")

    cliente = fabrica(settings)

    assert cliente.meta.region_name == "us-east-1"
    assert cliente.meta.endpoint_url == f"https://{servicio}.us-east-1.amazonaws.com"
