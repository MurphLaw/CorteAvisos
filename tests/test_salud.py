import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import settings_prod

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
def test_ca_00_16_la_app_no_expone_documentacion(ruta, app_env, ssm_con_clave):
    """CA-00.16: /docs, /redoc y /openapi.json no están en el contrato y responden 404.

    En prod, create_app() lee la clave de SSM (CA-01.12), por eso usa ssm_con_clave.
    """
    settings = settings_prod(app_env=app_env)
    cliente = TestClient(create_app(settings))

    assert cliente.get(ruta).status_code == 404
