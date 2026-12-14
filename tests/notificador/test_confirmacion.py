"""CA-03.2, CA-03.3 y CA-03.16: manejador del mensaje `confirmacion`."""

import logging
import re
from datetime import timedelta

import boto3
import pytest
from apoyo import AHORA, CLAVE, URL_PUBLICA, fallidos, registro
from moto.core import DEFAULT_ACCOUNT_ID
from moto.ses.models import ses_backends

from app import tokens as tokens_app
from notificador.correo import CorreoSES
from notificador.handler import handler

REMITENTE = "avisos@cortes.tu-dominio.com"
ANA = "ana@ejemplo.com"


def mensaje(**cambios) -> dict:
    return {
        "version": 1,
        "tipo": "confirmacion",
        "email": ANA,
        "barrios": ["san-fernando", "el-ingenio"],
    } | cambios


def enlace_del(texto: str) -> str:
    (enlace,) = re.findall(r"https://\S+/confirmar\?token=\S+", texto)
    return enlace


# --- Correo de confirmación (CA-03.3) ---


def test_ca_03_3_envia_un_unico_correo_de_confirmacion(lambda_con):
    """CA-03.3: un solo correo a `email`, con el asunto, los nombres de los barrios y la línea
    de "si no pediste esta suscripción"."""
    respuesta = handler({"Records": [registro("m1", mensaje())]}, None)

    assert fallidos(respuesta) == []
    ((destinatario, asunto, texto),) = lambda_con.correo.enviados
    assert destinatario == ANA
    assert asunto == "Confirma tu suscripción a AvisaCorte"
    assert "- San Fernando\n- El Ingenio\n" in texto
    assert "Si no pediste esta suscripción, ignora este correo" in texto


def test_ca_03_3_el_enlace_lo_acepta_la_app(lambda_con):
    """CA-03.3: el enlace es URL_PUBLICA + /confirmar?token=…, con un token confirmar que la
    app acepta: correo, barrios y emitido en el momento del envío, válido 48 horas."""
    handler({"Records": [registro("m1", mensaje())]}, None)

    ((_, _, texto),) = lambda_con.correo.enviados
    enlace = enlace_del(texto)
    assert enlace.startswith(f"{URL_PUBLICA}/confirmar?token=")
    token = enlace.split("token=", 1)[1]

    carga = tokens_app.verificar(CLAVE, token, tokens_app.CONFIRMAR, AHORA + timedelta(hours=47))
    assert carga.email == ANA
    assert carga.barrios == ["san-fernando", "el-ingenio"]
    assert carga.emitido == AHORA
    with pytest.raises(tokens_app.TokenInvalido):
        tokens_app.verificar(CLAVE, token, tokens_app.CONFIRMAR, AHORA + timedelta(hours=48))


def test_ca_03_3_sale_por_ses_desde_el_remitente(lambda_con):
    """CA-03.3: con SES (moto, identidad verificada) el correo sale desde REMITENTE."""
    ses = boto3.client("ses", region_name="us-east-1")
    ses.verify_domain_identity(Domain="cortes.tu-dominio.com")
    lambda_con.correo = CorreoSES(ses, REMITENTE)

    respuesta = handler({"Records": [registro("m1", mensaje())]}, None)

    assert fallidos(respuesta) == []
    (enviado,) = ses_backends[DEFAULT_ACCOUNT_ID]["us-east-1"].sent_messages
    assert enviado.source == REMITENTE
    assert enviado.destinations["ToAddresses"] == [ANA]
    assert enviado.subject == "Confirma tu suscripción a AvisaCorte"


def test_ca_03_12_la_confirmacion_respeta_el_ritmo(lambda_con):
    """CA-03.12: la confirmación también espera su turno antes de enviar."""
    handler({"Records": [registro("m1", mensaje()), registro("m2", mensaje())]}, None)

    assert lambda_con.ritmo.turnos == 2


# --- Campos del contrato (CA-03.2) ---


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"email": None}, "email"),
        ({"email": ""}, "email"),
        ({"email": 7}, "email"),
        ({"barrios": None}, "barrios"),
        ({"barrios": []}, "barrios"),
        ({"barrios": "san-fernando"}, "barrios"),
        ({"barrios": ["san-fernando", 3]}, "barrios"),
    ],
)
def test_ca_03_2_confirmacion_sin_un_campo_falla(lambda_con, caplog, cambios, motivo):
    """CA-03.2: sin `email` o sin `barrios` válidos, el mensaje falla con el motivo y no se
    envía nada."""
    caplog.set_level(logging.INFO)
    cuerpo = {k: v for k, v in (mensaje() | cambios).items() if v is not None}

    respuesta = handler({"Records": [registro("m1", cuerpo)]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert lambda_con.correo.enviados == []
    assert motivo in caplog.text


# --- Logs (CA-03.16) ---


def test_ca_03_16_log_del_envio_sin_correo_ni_token(lambda_con, caplog):
    """CA-03.16: una línea por correo enviado, con la plantilla y el correo enmascarado; el
    log no tiene el correo completo ni el token."""
    caplog.set_level(logging.INFO)

    handler({"Records": [registro("m1", mensaje())]}, None)

    ((_, _, texto),) = lambda_con.correo.enviados
    token = enlace_del(texto).split("token=", 1)[1]
    assert "Correo confirmacion enviado a a***@ejemplo.com" in caplog.text
    assert ANA not in caplog.text
    assert token not in caplog.text
