import json

import boto3
import pytest
from moto import mock_aws

from notificador.local import main, una_vuelta


@pytest.fixture
def cola():
    with mock_aws():
        sqs = boto3.client("sqs", region_name="us-east-1")
        # Visibilidad 0: un mensaje que no se borra vuelve a estar disponible de inmediato.
        url = sqs.create_queue(
            QueueName="avisacorte-avisos", Attributes={"VisibilityTimeout": "0"}
        )["QueueUrl"]
        yield sqs, url


def encolar(sqs, url, **mensaje):
    sqs.send_message(QueueUrl=url, MessageBody=json.dumps({"version": 1, **mensaje}))


def tipos_en_cola(sqs, url) -> list[str]:
    mensajes = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
    return sorted(json.loads(m["Body"])["tipo"] for m in mensajes)


def test_ca_00_15_una_vuelta_borra_procesados_y_deja_fallidos(cola):
    """CA-00.15: se borran los mensajes procesados y quedan los de batchItemFailures."""
    sqs, url = cola
    encolar(sqs, url, tipo="aviso", corte_id="01JD")
    encolar(sqs, url, tipo="recordatorio", corte_id="01JD")
    eventos = []

    def handler_falso(evento, _context):
        eventos.append(evento)
        fallidos = [
            r["messageId"]
            for r in evento["Records"]
            if json.loads(r["body"])["tipo"] == "recordatorio"
        ]
        return {"batchItemFailures": [{"itemIdentifier": m} for m in fallidos]}

    procesados = una_vuelta(sqs, url, handler=handler_falso, espera=0)

    assert procesados == 2
    assert tipos_en_cola(sqs, url) == ["recordatorio"]


def test_ca_00_15_arma_el_evento_con_formato_sqs_lambda(cola):
    """CA-00.15: el handler recibe un evento con el formato de SQS para Lambda."""
    sqs, url = cola
    encolar(sqs, url, tipo="aviso", corte_id="01JD")
    eventos = []

    def handler_falso(evento, _context):
        eventos.append(evento)
        return {"batchItemFailures": []}

    una_vuelta(sqs, url, handler=handler_falso, espera=0)

    (registro,) = eventos[0]["Records"]
    assert registro["eventSource"] == "aws:sqs"
    assert registro["messageId"]
    assert registro["receiptHandle"]
    assert json.loads(registro["body"]) == {"version": 1, "tipo": "aviso", "corte_id": "01JD"}


def test_ca_00_15_usa_el_handler_real_de_la_lambda(cola):
    """CA-00.15: por defecto llama al handler de la Lambda; un tipo sin manejador queda en cola."""
    sqs, url = cola
    encolar(sqs, url, tipo="aviso", corte_id="01JD")

    una_vuelta(sqs, url, espera=0)

    assert tipos_en_cola(sqs, url) == ["aviso"]


def test_ca_00_15_cola_vacia_no_llama_al_handler(cola):
    """CA-00.15: sin mensajes, la vuelta no invoca el handler."""
    sqs, url = cola

    def handler_prohibido(_evento, _context):
        raise AssertionError("No debe llamarse con la cola vacía")

    assert una_vuelta(sqs, url, handler=handler_prohibido, espera=0) == 0


def test_ca_00_15_se_niega_a_correr_fuera_de_local(monkeypatch):
    """CA-00.15: notificador-local solo corre con APP_ENV=local, para no enviar por SES."""
    monkeypatch.setenv("APP_ENV", "prod")

    with pytest.raises(SystemExit, match="local"):
        main()
