import logging

import pytest

# Variables de specs/02-arquitectura.md que lee la app.
VARIABLES_APP = [
    "APP_ENV",
    "AWS_REGION",
    "TABLA_BARRIOS",
    "TABLA_SUSCRIPCIONES",
    "TABLA_CORTES",
    "COLA_AVISOS_URL",
    "SCHEDULER_GRUPO",
    "SCHEDULER_ROL_ARN",
    "PARAM_CLAVE_TOKENS",
    "URL_PUBLICA",
    "HORAS_RECORDATORIO",
    "DYNAMODB_ENDPOINT",
    "SQS_ENDPOINT",
    # Solo la Lambda.
    "REMITENTE",
]


@pytest.fixture(autouse=True)
def credenciales_aws_falsas(monkeypatch):
    """Ninguna prueba puede llegar a la cuenta real de AWS."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)


@pytest.fixture(autouse=True)
def log_de_la_app_limpio():
    """create_app() agrega un handler al logger "app"; cada prueba empieza y termina sin él."""
    log = logging.getLogger("app")
    log.handlers.clear()
    log.setLevel(logging.NOTSET)
    yield
    log.handlers.clear()
    log.setLevel(logging.NOTSET)


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch):
    """Las pruebas no dependen de las variables de la máquina que las corre."""
    for nombre in VARIABLES_APP:
        monkeypatch.delenv(nombre, raising=False)


# Configuración de prod con valores de ejemplo (sin cuenta real) y el parámetro de la clave.
PARAM_CLAVE = "/avisacorte/clave-tokens"
CLAVE_PROD = "clave-de-prueba-para-prod"


def settings_prod(**cambios):
    from app.config import Settings

    valores = {
        "app_env": "prod",
        "cola_avisos_url": "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
        "scheduler_rol_arn": "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler",
        "param_clave_tokens": PARAM_CLAVE,
        "url_publica": "https://cortes.tu-dominio.com",
    }
    return Settings(**(valores | cambios))


@pytest.fixture
def ssm_con_clave():
    """SSM simulado con el parámetro SecureString de la clave de tokens (CA-I03.3)."""
    import boto3
    from moto import mock_aws

    with mock_aws():
        ssm = boto3.client("ssm", region_name="us-east-1")
        ssm.put_parameter(Name=PARAM_CLAVE, Value=CLAVE_PROD, Type="SecureString")
        yield ssm
