import json
import logging

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from moto import mock_aws

from notificador import handler as modulo
from notificador.correo import CorreoSES
from notificador.dependencias import ErrorConfiguracion
from notificador.handler import handler
from notificador.manejadores import MensajeInvalido


def registro(message_id: str, cuerpo) -> dict:
    """Un registro con el formato del evento SQS → Lambda."""
    body = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)
    return {"messageId": message_id, "body": body, "eventSource": "aws:sqs"}


def fallidos(respuesta: dict) -> list[str]:
    return [f["itemIdentifier"] for f in respuesta["batchItemFailures"]]


@pytest.fixture
def manejador_que_anota(monkeypatch):
    """Registra un manejador de `aviso` que anota lo que recibe."""
    recibidos = []
    monkeypatch.setitem(modulo.MANEJADORES, "aviso", lambda m, d: recibidos.append((m, d)))
    return recibidos


# --- Formato de respuesta (CA-00.13) ---


def test_ca_00_13_lote_vacio_responde_sin_fallidos():
    """CA-00.13: un lote vacío responde con el formato de respuesta parcial y nada fallido."""
    assert handler({"Records": []}, None) == {"batchItemFailures": []}


def test_ca_00_13_solo_fallan_los_mensajes_con_problemas(
    monkeypatch, manejador_que_anota, dependencias_fijas
):
    """CA-00.13: en un lote mixto, solo los mensajes con problemas quedan en batchItemFailures."""

    def explota(_mensaje, _deps):
        raise RuntimeError("falla de prueba")

    monkeypatch.setitem(modulo.MANEJADORES, "cancelacion", explota)
    evento = {
        "Records": [
            registro("ok", {"version": 1, "tipo": "aviso", "corte_id": "01JD"}),
            registro("sin-manejador", {"version": 1, "tipo": "otro", "corte_id": "01JD"}),
            registro("explota", {"version": 1, "tipo": "cancelacion", "corte_id": "01JD"}),
            registro("no-json", "esto no es JSON"),
        ]
    }

    respuesta = handler(evento, None)

    assert fallidos(respuesta) == ["sin-manejador", "explota", "no-json"]
    assert manejador_que_anota == [
        ({"version": 1, "tipo": "aviso", "corte_id": "01JD"}, dependencias_fijas)
    ]


# --- Mensajes inválidos (CA-03.1, CA-03.2) ---


@pytest.mark.parametrize(
    ("cuerpo", "motivo"),
    [
        ("esto no es JSON", "no es JSON"),
        ("[1, 2]", "no es un objeto JSON"),
        ({"tipo": "aviso", "corte_id": "01JD"}, "version"),
        ({"version": 2, "tipo": "aviso", "corte_id": "01JD"}, "version"),
        ({"version": "1", "tipo": "aviso", "corte_id": "01JD"}, "version"),
        ({"version": True, "tipo": "aviso", "corte_id": "01JD"}, "version"),
        ({"version": 1, "tipo": "otro", "corte_id": "01JD"}, "tipo desconocido"),
        ({"version": 1, "corte_id": "01JD"}, "tipo desconocido"),
    ],
)
def test_ca_03_1_mensaje_invalido_falla_con_su_motivo(cuerpo, motivo, manejador_que_anota, caplog):
    """CA-03.1: JSON inválido, version distinta de 1 o tipo desconocido: se registra el motivo
    con el messageId y el mensaje se reporta como fallido (termina en la DLQ)."""
    caplog.set_level(logging.INFO)

    respuesta = handler({"Records": [registro("m-invalido", cuerpo)]}, None)

    assert fallidos(respuesta) == ["m-invalido"]
    assert manejador_que_anota == []
    assert "m-invalido" in caplog.text
    assert motivo in caplog.text


def test_ca_03_1_los_demas_mensajes_del_lote_se_procesan(manejador_que_anota):
    """CA-03.1: un mensaje inválido no impide procesar los demás del lote."""
    evento = {
        "Records": [
            registro("malo", {"version": 2, "tipo": "aviso", "corte_id": "01JD"}),
            registro("bueno", {"version": 1, "tipo": "aviso", "corte_id": "01JD"}),
        ]
    }

    assert fallidos(handler(evento, None)) == ["malo"]
    assert len(manejador_que_anota) == 1


def test_ca_03_2_campo_que_falta_falla_con_el_motivo(monkeypatch, caplog):
    """CA-03.2: un manejador que encuentra un campo inválido lanza MensajeInvalido; el mensaje
    se reporta como fallido y el motivo queda en el log."""
    caplog.set_level(logging.INFO)

    def sin_corte_id(_mensaje, _deps):
        raise MensajeInvalido("falta corte_id")

    monkeypatch.setitem(modulo.MANEJADORES, "aviso", sin_corte_id)

    respuesta = handler({"Records": [registro("m1", {"version": 1, "tipo": "aviso"})]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert "m1" in caplog.text
    assert "falta corte_id" in caplog.text


# --- Fallos de AWS (CA-03.11, CA-03.16) ---


def test_fallo_de_aws_registra_la_operacion(monkeypatch, caplog):
    """Un ClientError deja el mensaje fallido y registra la operación y el código de AWS."""
    caplog.set_level(logging.INFO)

    def rechaza(_mensaje, _deps):
        raise ClientError(
            {"Error": {"Code": "MessageRejected", "Message": "Email address is not verified"}},
            "SendEmail",
        )

    monkeypatch.setitem(modulo.MANEJADORES, "aviso", rechaza)

    respuesta = handler({"Records": [registro("m1", {"version": 1, "tipo": "aviso"})]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert "SendEmail" in caplog.text
    assert "MessageRejected" in caplog.text


def test_error_de_conexion_registra_el_tipo(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    def sin_red(_mensaje, _deps):
        raise EndpointConnectionError(endpoint_url="https://email.us-east-1.amazonaws.com")

    monkeypatch.setitem(modulo.MANEJADORES, "aviso", sin_red)

    respuesta = handler({"Records": [registro("m1", {"version": 1, "tipo": "aviso"})]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert "EndpointConnectionError" in caplog.text


def test_ca_03_16_el_log_no_incluye_el_cuerpo_del_mensaje(monkeypatch, caplog):
    """CA-03.16 (y CA-00.13): ningún fallo escribe el cuerpo, que puede traer un correo."""
    caplog.set_level(logging.INFO)

    def explota(_mensaje, _deps):
        raise RuntimeError("falla de prueba")

    monkeypatch.setitem(modulo.MANEJADORES, "confirmacion", explota)
    cuerpos = [
        {"version": 1, "tipo": "confirmacion", "email": "ana@ejemplo.com", "barrios": []},
        {"version": 2, "tipo": "correo", "email": "beto@ejemplo.com"},
        '{"email": "caro@ejemplo.com", sin cerrar',
    ]

    handler({"Records": [registro(f"m{i}", c) for i, c in enumerate(cuerpos)]}, None)

    for correo in ("ana@ejemplo.com", "beto@ejemplo.com", "caro@ejemplo.com"):
        assert correo not in caplog.text


# --- Dependencias en la primera invocación (CA-03.14, CA-03.15) ---

ENTORNO_PROD = {
    "APP_ENV": "prod",
    "COLA_AVISOS_URL": "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
    "URL_PUBLICA": "https://cortes.tu-dominio.com",
    "PARAM_CLAVE_TOKENS": "/avisacorte/clave-tokens",
    "REMITENTE": "avisos@cortes.tu-dominio.com",
}


@pytest.fixture
def lambda_en_prod(monkeypatch):
    """Una Lambda recién cargada en prod: sin Dependencias, con el entorno y SSM de moto."""
    monkeypatch.setattr(modulo, "DEPENDENCIAS", None)
    for nombre, valor in ENTORNO_PROD.items():
        monkeypatch.setenv(nombre, valor)
    with mock_aws():
        ssm = boto3.client("ssm", region_name="us-east-1")
        ssm.put_parameter(
            Name="/avisacorte/clave-tokens", Value="clave-de-prueba", Type="SecureString"
        )
        yield


def test_ca_03_15_primera_invocacion_arma_ses_antes_del_primer_mensaje(lambda_en_prod, monkeypatch):
    """CA-03.15: en prod, el primer mensaje ya recibe el adaptador de SES."""
    recibidos = []
    monkeypatch.setitem(modulo.MANEJADORES, "aviso", lambda m, d: recibidos.append(d))

    handler({"Records": [registro("m1", {"version": 1, "tipo": "aviso"})]}, None)

    (deps,) = recibidos
    assert isinstance(deps.correo, CorreoSES)
    assert deps.clave == b"clave-de-prueba"


def test_ca_03_14_la_configuracion_se_arma_una_vez_por_contenedor(lambda_en_prod, monkeypatch):
    """CA-03.14: varias invocaciones del mismo contenedor leen SSM una sola vez."""
    armadas = []
    original = modulo.desde_entorno

    def contando(entorno):
        armadas.append(1)
        return original(entorno)

    monkeypatch.setattr(modulo, "desde_entorno", contando)

    for _ in range(3):
        handler({"Records": []}, None)

    assert len(armadas) == 1


def test_ca_03_14_sin_variable_la_invocacion_falla_nombrandola(lambda_en_prod, monkeypatch):
    """CA-03.14: si falta una variable, la invocación falla con un error que la nombra y el
    lote vuelve a la cola."""
    monkeypatch.delenv("REMITENTE")

    with pytest.raises(ErrorConfiguracion, match="REMITENTE"):
        handler({"Records": [registro("m1", {"version": 1, "tipo": "aviso"})]}, None)

    assert modulo.DEPENDENCIAS is None
