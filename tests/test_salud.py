import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

# Puerto 1: nada escucha ahí, así que cualquier llamada a DynamoDB o SQS fallaría.
CERRADO = "http://127.0.0.1:1"


def test_ca_04_3_health_responde_ok_sin_aws():
    """CA-04.3: GET /health responde 200 {"estado": "ok"} sin consultar DynamoDB ni SQS."""
    settings = Settings(dynamodb_endpoint=CERRADO, sqs_endpoint=CERRADO)
    cliente = TestClient(create_app(settings))

    respuesta = cliente.get("/health")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


@pytest.mark.parametrize("ruta", ["/docs", "/redoc", "/openapi.json"])
@pytest.mark.parametrize("app_env", ["local", "prod"])
def test_ca_00_16_la_app_no_expone_documentacion(ruta, app_env):
    """CA-00.16: /docs, /redoc y /openapi.json no están en el contrato y responden 404."""
    settings = Settings(
        app_env=app_env,
        cola_avisos_url="https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
        scheduler_rol_arn="arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler",
        param_clave_tokens="/avisacorte/clave-tokens",
        url_publica="https://cortes.tu-dominio.com",
    )
    cliente = TestClient(create_app(settings))

    assert cliente.get(ruta).status_code == 404
