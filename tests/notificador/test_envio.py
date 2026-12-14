"""CA-03.2, CA-03.7, CA-03.9 a CA-03.12 y CA-03.16: manejador del mensaje `correo`."""

import logging
import re

import boto3
import pytest
from apoyo import CLAVE, URL_PUBLICA, fallidos, registro
from botocore.exceptions import ClientError
from moto.core import DEFAULT_ACCOUNT_ID
from moto.ses.models import ses_backends

from app import tokens as tokens_app
from app.cortes import Corte, Cortes
from notificador.correo import CorreoSES, Ritmo
from notificador.handler import handler

CORTE_ID = "01JD0000000000000000000000"
REMITENTE = "avisos@cortes.tu-dominio.com"
ANA = "ana@ejemplo.com"


def guardar_corte(deps, estado="programado", fuente_url="https://www.emcali.com.co/anuncio"):
    cortes = Cortes(deps.dynamodb, deps.tabla_cortes)
    cortes.crear(
        Corte(
            corte_id=CORTE_ID,
            servicio="energia",
            barrios=["san-fernando", "el-ingenio"],
            # 8:00 a. m. a 2:00 p. m. del 14 de diciembre en hora de Colombia.
            inicio="2026-12-14T13:00:00Z",
            fin="2026-12-14T19:00:00Z",
            descripcion="Cambio de transformador.",
            estado="programado",
            creado_por="admin@avisacorte.local",
            mes="2026-12",
            fuente_url=fuente_url,
        )
    )
    if estado == "cancelado":
        cortes.cancelar(CORTE_ID)


def correo(plantilla="aviso", email=ANA, message_id="m1", **cambios) -> dict:
    cuerpo = {
        "version": 1,
        "tipo": "correo",
        "plantilla": plantilla,
        "corte_id": CORTE_ID,
        "email": email,
    } | cambios
    return registro(message_id, {k: v for k, v in cuerpo.items() if v is not None})


def enlace_de_baja(texto: str) -> str:
    (enlace,) = re.findall(r"https://\S+/baja\?token=\S+", texto)
    return enlace


# --- Envío (CA-03.9) ---


@pytest.mark.parametrize(
    ("plantilla", "estado", "asunto"),
    [
        ("aviso", "programado", "Corte de energía en San Fernando y El Ingenio el 14 de diciembre"),
        (
            "recordatorio",
            "programado",
            "Recordatorio: corte de energía en San Fernando y El Ingenio el 14 de diciembre",
        ),
        (
            "cancelacion",
            "cancelado",
            "Cancelado: corte de energía en San Fernando y El Ingenio el 14 de diciembre",
        ),
    ],
)
def test_ca_03_9_envia_un_correo_con_los_datos_del_corte(lambda_con, plantilla, estado, asunto):
    """CA-03.9: un solo correo con servicio, barrios, horario de Colombia, descripción, fuente y
    enlace de baja, y el asunto de su plantilla."""
    guardar_corte(lambda_con, estado=estado)

    respuesta = handler({"Records": [correo(plantilla)]}, None)

    assert fallidos(respuesta) == []
    ((destinatario, asunto_enviado, texto),) = lambda_con.correo.enviados
    assert destinatario == ANA
    assert asunto_enviado == asunto
    for parte in (
        "corte programado de energía",
        "- San Fernando\n- El Ingenio\n",
        "Desde: 14 de diciembre de 2026, 8:00 a. m.",
        "Hasta: 14 de diciembre de 2026, 2:00 p. m.",
        "Cambio de transformador.",
        "Anuncio original: https://www.emcali.com.co/anuncio",
    ):
        assert parte in texto


def test_ca_03_9_sin_fuente_no_hay_enlace_a_la_fuente(lambda_con):
    guardar_corte(lambda_con, fuente_url=None)

    handler({"Records": [correo()]}, None)

    ((_, _, texto),) = lambda_con.correo.enviados
    assert "Anuncio original" not in texto


def test_ca_03_9_el_enlace_de_baja_lo_acepta_la_app(lambda_con):
    """CA-03.9: URL_PUBLICA + /baja?token=…, con un token baja del destinatario que la app
    acepta."""
    guardar_corte(lambda_con)

    handler({"Records": [correo()]}, None)

    ((_, _, texto),) = lambda_con.correo.enviados
    enlace = enlace_de_baja(texto)
    assert enlace.startswith(f"{URL_PUBLICA}/baja?token=")
    token = enlace.split("token=", 1)[1]
    carga = tokens_app.verificar(CLAVE, token, tokens_app.BAJA, lambda_con.reloj())
    assert carga.email == ANA


def test_ca_03_9_sale_por_ses_desde_el_remitente(lambda_con):
    """CA-03.9: con SES (moto, identidad verificada) el correo sale desde REMITENTE."""
    guardar_corte(lambda_con)
    ses = boto3.client("ses", region_name="us-east-1")
    ses.verify_domain_identity(Domain="cortes.tu-dominio.com")
    lambda_con.correo = CorreoSES(ses, REMITENTE)

    respuesta = handler({"Records": [correo()]}, None)

    assert fallidos(respuesta) == []
    (enviado,) = ses_backends[DEFAULT_ACCOUNT_ID]["us-east-1"].sent_messages
    assert enviado.source == REMITENTE
    assert enviado.destinations["ToAddresses"] == [ANA]
    assert enviado.subject.startswith("Corte de energía en San Fernando")


# --- Corte cancelado (CA-03.10) ---


@pytest.mark.parametrize(
    ("plantilla", "estado"),
    [("aviso", "cancelado"), ("recordatorio", "cancelado"), ("cancelacion", "programado")],
)
def test_ca_03_10_estado_que_no_corresponde_no_envia(lambda_con, caplog, plantilla, estado):
    """CA-03.10: un aviso o recordatorio de un corte que ya está cancelado no se envía (y una
    cancelación de uno programado tampoco); el mensaje se da por procesado."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con, estado=estado)

    respuesta = handler({"Records": [correo(plantilla)]}, None)

    assert fallidos(respuesta) == []
    assert lambda_con.correo.enviados == []
    assert CORTE_ID in caplog.text


# --- Rechazos y fallos (CA-03.7, CA-03.11) ---


class CorreoQueRechaza:
    """SES que rechaza un destinatario, como en sandbox con una dirección no verificada."""

    def __init__(self, rechazado):
        self.rechazado = rechazado
        self.enviados = []

    def enviar(self, destinatario, asunto, texto):
        if destinatario == self.rechazado:
            raise ClientError(
                {"Error": {"Code": "MessageRejected", "Message": "Email address is not verified"}},
                "SendEmail",
            )
        self.enviados.append(destinatario)


def test_ca_03_11_ses_rechaza_uno_solo_falla_ese(lambda_con, caplog):
    """CA-03.11: si SES rechaza un envío, solo ese mensaje queda en batchItemFailures y los
    demás se envían una sola vez."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con)
    lambda_con.correo = CorreoQueRechaza("beto@ejemplo.com")
    lote = [
        correo(email="ana@ejemplo.com", message_id="m1"),
        correo(email="beto@ejemplo.com", message_id="m2"),
        correo(email="caro@ejemplo.com", message_id="m3"),
    ]

    respuesta = handler({"Records": lote}, None)

    assert fallidos(respuesta) == ["m2"]
    assert lambda_con.correo.enviados == ["ana@ejemplo.com", "caro@ejemplo.com"]
    assert "SendEmail" in caplog.text
    assert "MessageRejected" in caplog.text


def test_ca_03_11_falla_la_lectura_del_corte(lambda_con):
    """CA-03.11: si falla la lectura del corte, el mensaje se reporta como fallido."""
    guardar_corte(lambda_con)

    class DynamoQueFalla:
        def get_item(self, **_kwargs):
            raise ClientError(
                {"Error": {"Code": "InternalServerError", "Message": "falla"}}, "GetItem"
            )

    lambda_con.dynamodb = DynamoQueFalla()

    assert fallidos(handler({"Records": [correo()]}, None)) == ["m1"]
    assert lambda_con.correo.enviados == []


def test_ca_03_7_correo_de_un_corte_inexistente_falla(lambda_con, caplog):
    """CA-03.7: un correo con un corte_id que no existe se registra y se reporta como fallido."""
    caplog.set_level(logging.INFO)

    respuesta = handler({"Records": [correo()]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert CORTE_ID in caplog.text
    assert lambda_con.correo.enviados == []


# --- Ritmo (CA-03.12) ---


class Reloj:
    def __init__(self):
        self.ahora = 0.0
        self.dormido = []

    def __call__(self):
        return self.ahora

    def dormir(self, segundos):
        self.dormido.append(segundos)
        self.ahora += segundos


def test_ca_03_12_espera_entre_envios(lambda_con):
    """CA-03.12: con CORREOS_POR_SEGUNDO=1, entre un envío y el siguiente pasa al menos 1 s."""
    guardar_corte(lambda_con)
    reloj = Reloj()
    lambda_con.ritmo = Ritmo(1, reloj=reloj, dormir=reloj.dormir)
    lote = [correo(email=f"vecino{i}@ejemplo.com", message_id=f"m{i}") for i in range(3)]

    respuesta = handler({"Records": lote}, None)

    assert fallidos(respuesta) == []
    assert len(lambda_con.correo.enviados) == 3
    assert reloj.dormido == [pytest.approx(1.0), pytest.approx(1.0)]


def test_ca_03_12_sin_envio_no_hay_espera(lambda_con):
    """Un correo que no se envía (corte cancelado) no gasta un turno."""
    guardar_corte(lambda_con, estado="cancelado")

    handler({"Records": [correo("aviso")]}, None)

    assert lambda_con.ritmo.turnos == 0


# --- Campos del contrato (CA-03.2) ---


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"plantilla": None}, "plantilla"),
        ({"plantilla": "confirmacion"}, "plantilla"),
        ({"plantilla": "otra"}, "plantilla"),
        ({"corte_id": None}, "corte_id"),
        ({"email": None}, "email"),
        ({"email": ""}, "email"),
    ],
)
def test_ca_03_2_correo_con_un_campo_invalido_falla(lambda_con, caplog, cambios, motivo):
    """CA-03.2: sin plantilla válida, corte_id o email, el mensaje falla con el motivo."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con)

    respuesta = handler({"Records": [correo(**cambios)]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert lambda_con.correo.enviados == []
    assert motivo in caplog.text


# --- Logs (CA-03.16) ---


def test_ca_03_16_linea_por_correo_enviado_sin_correo_ni_token(lambda_con, caplog):
    """CA-03.16: una línea por correo enviado con la plantilla y el corte_id; sin el correo
    completo ni el token."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con)

    handler({"Records": [correo("recordatorio")]}, None)

    ((_, _, texto),) = lambda_con.correo.enviados
    token = enlace_de_baja(texto).split("token=", 1)[1]
    assert f"Correo recordatorio enviado a a***@ejemplo.com (corte {CORTE_ID})" in caplog.text
    assert ANA not in caplog.text
    assert token not in caplog.text
