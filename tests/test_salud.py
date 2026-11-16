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
