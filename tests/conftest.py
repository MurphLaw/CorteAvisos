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
def entorno_limpio(monkeypatch):
    """Las pruebas no dependen de las variables de la máquina que las corre."""
    for nombre in VARIABLES_APP:
        monkeypatch.delenv(nombre, raising=False)
