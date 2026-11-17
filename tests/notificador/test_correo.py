import logging

import boto3
import pytest
from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID
from moto.ses.models import ses_backends

from notificador.correo import CorreoLocal, CorreoSES, correo_desde_entorno, enmascarar

REMITENTE = "avisos@cortes.tu-dominio.com"
DESTINATARIO = "ana@ejemplo.com"


@mock_aws
def test_ca_00_14_ses_envia_desde_remitente():
    """CA-00.14: con SES simulado y la identidad verificada, el correo sale desde REMITENTE."""
    ses = boto3.client("ses", region_name="us-east-1")
    ses.verify_domain_identity(Domain="cortes.tu-dominio.com")

    CorreoSES(ses, REMITENTE).enviar(DESTINATARIO, "Asunto de prueba", "Cuerpo de prueba")

    (enviado,) = ses_backends[DEFAULT_ACCOUNT_ID]["us-east-1"].sent_messages
    assert enviado.source == REMITENTE
    assert enviado.destinations["ToAddresses"] == [DESTINATARIO]
    assert enviado.subject == "Asunto de prueba"


def test_ca_00_14_local_escribe_en_el_log_y_no_llama_a_ses(caplog, monkeypatch):
    """CA-00.14: el adaptador local escribe el correo en el log y no crea un cliente de SES."""
    caplog.set_level(logging.INFO)

    def prohibido(*_args, **_kwargs):
        raise AssertionError("El adaptador local no debe crear clientes de AWS")

    monkeypatch.setattr(boto3, "client", prohibido)

    CorreoLocal().enviar(DESTINATARIO, "Asunto de prueba", "Cuerpo de prueba")

    assert "Asunto de prueba" in caplog.text
    assert "Cuerpo de prueba" in caplog.text


def test_ca_00_14_local_enmascara_el_destinatario(caplog):
    """CA-00.14 y CA-01.7: el log del correo local no muestra el correo completo."""
    caplog.set_level(logging.INFO)

    CorreoLocal().enviar(DESTINATARIO, "Asunto", "Cuerpo")

    assert DESTINATARIO not in caplog.text
    assert "a***@ejemplo.com" in caplog.text


@pytest.mark.parametrize(
    ("correo", "esperado"),
    [
        ("ana@ejemplo.com", "a***@ejemplo.com"),
        ("s@x.example", "s***@x.example"),
        ("sin-arroba", "***"),
    ],
)
def test_ca_00_14_enmascarar(correo, esperado):
    """CA-01.7: el correo se enmascara como s***@dominio.com."""
    assert enmascarar(correo) == esperado


def test_ca_00_14_entorno_local_elige_correo_local(monkeypatch):
    """CA-00.14: con APP_ENV=local se usa el adaptador local."""
    monkeypatch.setenv("APP_ENV", "local")

    assert isinstance(correo_desde_entorno(), CorreoLocal)


@mock_aws
def test_ca_00_14_entorno_prod_elige_ses_con_remitente(monkeypatch):
    """CA-00.14: fuera de local se usa SES con el remitente de REMITENTE."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("REMITENTE", REMITENTE)

    correo = correo_desde_entorno()

    assert isinstance(correo, CorreoSES)
    assert correo.remitente == REMITENTE


def test_ca_00_14_prod_sin_remitente_falla_nombrandolo(monkeypatch):
    """CA-00.14: sin REMITENTE, correo_desde_entorno() falla nombrando la variable."""
    monkeypatch.setenv("APP_ENV", "prod")

    with pytest.raises(RuntimeError, match="REMITENTE"):
        correo_desde_entorno()
