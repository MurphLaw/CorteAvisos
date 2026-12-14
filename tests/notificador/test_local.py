import json
import logging

import boto3
import pytest
from moto import mock_aws

from notificador import handler as modulo_handler
from notificador.correo import CorreoLocal
from notificador.local import main, preparar, una_vuelta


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
    encolar(sqs, url, tipo="otro", corte_id="01JD")

    una_vuelta(sqs, url, espera=0)

    assert tipos_en_cola(sqs, url) == ["otro"]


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


def test_ca_00_15_al_arrancar_deja_el_correo_local_para_los_manejadores(monkeypatch):
    """CA-00.15 y CA-03.15: al arrancar, notificador-local deja en el handler las Dependencias
    con el correo local."""
    monkeypatch.setattr(modulo_handler, "DEPENDENCIAS", None)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SQS_ENDPOINT", "http://localhost:9324")
    monkeypatch.setenv("COLA_AVISOS_URL", "http://localhost:9324/000000000000/avisacorte-avisos")

    sqs, cola_url = preparar()

    assert isinstance(modulo_handler.DEPENDENCIAS.correo, CorreoLocal)
    assert sqs.meta.endpoint_url == "http://localhost:9324"
    assert cola_url == "http://localhost:9324/000000000000/avisacorte-avisos"


def test_ca_00_15_un_manejador_envia_con_el_correo_local(cola, monkeypatch, caplog):
    """CA-00.15: tras preparar(), un manejador que usa el correo de sus Dependencias deja el
    correo en el log."""
    caplog.set_level(logging.INFO)
    sqs, url = cola
    monkeypatch.setattr(modulo_handler, "DEPENDENCIAS", None)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SQS_ENDPOINT", "http://localhost:9324")
    monkeypatch.setenv("COLA_AVISOS_URL", url)
    preparar()

    def confirmacion_falsa(mensaje, deps):
        deps.correo.enviar(mensaje["email"], "Confirma tu suscripción", "Enlace")

    monkeypatch.setitem(modulo_handler.MANEJADORES, "confirmacion", confirmacion_falsa)
    encolar(sqs, url, tipo="confirmacion", email="ana@ejemplo.com", barrios=["el-ingenio"])

    una_vuelta(sqs, url, espera=0)

    assert "Correo local para a***@ejemplo.com | Confirma tu suscripción" in caplog.text
    assert "ana@ejemplo.com" not in caplog.text
    assert tipos_en_cola(sqs, url) == []
