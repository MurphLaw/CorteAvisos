"""POST /api/suscripciones (F01, CA-01.1 a CA-01.6; CA-01.14 a través de la ruta)."""

import json
import logging
import re

import boto3
import pytest
from fastapi.testclient import TestClient

from app.cola import mensaje_confirmacion
from app.config import Settings
from app.main import create_app
from scripts.local.inicializar import inicializar
from tests.conftest import settings_prod

RUTA = "/api/suscripciones"
REVISA = {"mensaje": "Revisa tu correo"}
ANA = "ana@ejemplo.com"
TABLA = "avisacorte-suscripciones"
UTC_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SEIS_BARRIOS = ["alameda", "el-ingenio", "san-fernando-viejo", "granada", "versalles", "el-lido"]
CATALOGO = (
    "barrio_id,codigo_oficial,nombre,comuna,tipo\n"
    "alameda,0901,Alameda,9,barrio\n"
    "el-ingenio,1709,El Ingenio,17,barrio\n"
    "san-fernando-viejo,1910,San Fernando Viejo,19,barrio\n"
    "granada,0201,Granada,2,barrio\n"
    "versalles,0202,Versalles,2,barrio\n"
    "el-lido,1901,El Lido,19,barrio\n"
)


class Entorno:
    def __init__(self, dynamodb, sqs, cola_url, app):
        self.dynamodb, self.sqs, self.cola_url, self.app = dynamodb, sqs, cola_url, app
        self.cliente = TestClient(app)

    def suscripciones(self) -> dict[tuple[str, str], dict[str, str]]:
        items = self.dynamodb.scan(TableName=TABLA)["Items"]
        return {
            (i["barrio_id"]["S"], i["email"]["S"]): {
                "estado": i["estado"]["S"],
                "creado_en": i["creado_en"]["S"],
            }
            for i in items
        }

    def mensajes(self) -> list[dict]:
        recibidos = []
        while True:
            lote = self.sqs.receive_message(QueueUrl=self.cola_url, MaxNumberOfMessages=10)
            if not lote.get("Messages"):
                return recibidos
            recibidos += [json.loads(m["Body"]) for m in lote["Messages"]]


@pytest.fixture
def entorno(ssm_con_clave, tmp_path):
    """App en prod contra moto: tablas, catálogo de 6 barrios, cola y clave en SSM."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(CATALOGO, encoding="utf-8")
    dynamodb = boto3.client("dynamodb", region_name="us-east-1")
    inicializar(dynamodb, Settings(), csv)
    sqs = boto3.client("sqs", region_name="us-east-1")
    cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
    app = create_app(settings_prod(cola_avisos_url=cola_url))
    return Entorno(dynamodb, sqs, cola_url, app)


# CA-01.1


def test_ca_01_1_guarda_pendientes_encola_confirmacion_y_responde_202(entorno):
    """CA-01.1: un par pendiente por barrio, un solo mensaje confirmacion y 202."""
    respuesta = entorno.cliente.post(
        RUTA, json={"email": ANA, "barrios": ["san-fernando-viejo", "el-ingenio"]}
    )

    assert respuesta.status_code == 202
    assert respuesta.json() == REVISA
    guardadas = entorno.suscripciones()
    assert set(guardadas) == {("san-fernando-viejo", ANA), ("el-ingenio", ANA)}
    assert all(s["estado"] == "pendiente" for s in guardadas.values())
    assert all(UTC_ISO.match(s["creado_en"]) for s in guardadas.values())
    assert entorno.mensajes() == [mensaje_confirmacion(ANA, ["san-fernando-viejo", "el-ingenio"])]


def test_ca_01_1_acepta_hasta_cinco_barrios(entorno):
    """CA-01.1: 5 barrios distintos es el máximo permitido."""
    respuesta = entorno.cliente.post(RUTA, json={"email": ANA, "barrios": SEIS_BARRIOS[:5]})

    assert respuesta.status_code == 202
    assert len(entorno.suscripciones()) == 5


# CA-01.2


@pytest.mark.parametrize(
    ("cuerpo", "fragmento"),
    [
        ({"email": "ana", "barrios": ["el-ingenio"]}, "correo"),
        ({"email": "a" * 243 + "@ejemplo.com", "barrios": ["el-ingenio"]}, "correo"),
        ({"email": ANA, "barrios": []}, "al menos un barrio"),
        ({"email": ANA, "barrios": SEIS_BARRIOS}, "hasta 5 barrios"),
        ({"email": ANA, "barrios": ["el-ingenio", "no-existe"]}, "no-existe"),
        ({"barrios": ["el-ingenio"]}, "email"),
        ({"email": ANA}, "barrios"),
        ({"email": ANA, "barrios": "el-ingenio"}, "barrios"),
        ({"email": ANA, "barrios": [7]}, "barrios"),
        ([ANA, "el-ingenio"], "JSON"),
    ],
    ids=[
        "correo-invalido",
        "correo-largo",
        "sin-barrios",
        "seis-barrios",
        "fuera-del-catalogo",
        "falta-email",
        "falta-barrios",
        "barrios-no-lista",
        "barrio-no-texto",
        "no-es-objeto",
    ],
)
def test_ca_01_2_datos_invalidos_dan_422_sin_guardar_ni_encolar(entorno, cuerpo, fragmento):
    """CA-01.2: 422 con el motivo en español; no se guarda ni se encola nada."""
    respuesta = entorno.cliente.post(RUTA, json=cuerpo)

    assert respuesta.status_code == 422
    assert list(respuesta.json()) == ["mensaje"]
    assert fragmento in respuesta.json()["mensaje"]
    assert entorno.suscripciones() == {}
    assert entorno.mensajes() == []


@pytest.mark.parametrize(
    ("contenido", "tipo"),
    [("{no es json", "application/json"), ("email=ana@ejemplo.com", "text/plain")],
    ids=["json-roto", "no-json"],
)
def test_ca_01_2_cuerpo_que_no_es_json_da_422(entorno, contenido, tipo):
    """CA-01.2: un cuerpo que no es JSON da 422 con el motivo."""
    respuesta = entorno.cliente.post(RUTA, content=contenido, headers={"content-type": tipo})

    assert respuesta.status_code == 422
    assert "JSON" in respuesta.json()["mensaje"]
    assert entorno.suscripciones() == {}
    assert entorno.mensajes() == []


# CA-01.3


def test_ca_01_3_barrios_repetidos_cuentan_una_vez(entorno):
    """CA-01.3: [a, a, b] guarda dos pares y el mensaje lleva [a, b]."""
    respuesta = entorno.cliente.post(
        RUTA, json={"email": ANA, "barrios": ["el-ingenio", "el-ingenio", "alameda"]}
    )

    assert respuesta.status_code == 202
    assert set(entorno.suscripciones()) == {("el-ingenio", ANA), ("alameda", ANA)}
    assert entorno.mensajes() == [mensaje_confirmacion(ANA, ["el-ingenio", "alameda"])]


def test_ca_01_3_el_limite_se_cuenta_sin_repetidos(entorno):
    """CA-01.3: seis barrio_id con uno repetido son cinco distintos: se acepta."""
    barrios = SEIS_BARRIOS[:5] + [SEIS_BARRIOS[0]]

    respuesta = entorno.cliente.post(RUTA, json={"email": ANA, "barrios": barrios})

    assert respuesta.status_code == 202
    assert len(entorno.suscripciones()) == 5


# CA-01.4


def test_ca_01_4_guarda_y_encola_el_correo_normalizado(entorno):
    """CA-01.4: " Ana@Ejemplo.COM " se guarda y se encola como ana@ejemplo.com."""
    entorno.cliente.post(RUTA, json={"email": " Ana@Ejemplo.COM ", "barrios": ["el-ingenio"]})

    assert set(entorno.suscripciones()) == {("el-ingenio", ANA)}
    assert entorno.mensajes() == [mensaje_confirmacion(ANA, ["el-ingenio"])]


# CA-01.5


def test_ca_01_5_reusar_un_correo_confirmado_no_lo_revela(entorno):
    """CA-01.5: con un par confirmado, la respuesta y el mensaje son los de un correo nuevo,
    y el par sigue confirmado."""
    entorno.cliente.post(RUTA, json={"email": ANA, "barrios": ["el-ingenio"]})
    entorno.app.state.suscripciones.confirmar(ANA, ["el-ingenio"])
    entorno.mensajes()

    repetida = entorno.cliente.post(RUTA, json={"email": ANA, "barrios": ["el-ingenio"]})
    nueva = entorno.cliente.post(
        RUTA, json={"email": "luis@ejemplo.com", "barrios": ["el-ingenio"]}
    )

    assert (repetida.status_code, repetida.json()) == (nueva.status_code, nueva.json())
    assert repetida.status_code == 202
    assert entorno.mensajes() == [
        mensaje_confirmacion(ANA, ["el-ingenio"]),
        mensaje_confirmacion("luis@ejemplo.com", ["el-ingenio"]),
    ]
    assert entorno.suscripciones()[("el-ingenio", ANA)]["estado"] == "confirmada"


def test_ca_01_5_una_pendiente_sigue_pendiente_y_se_reencola(entorno):
    """CA-01.5: suscribirse otra vez a un barrio pendiente vuelve a encolar la confirmación."""
    for _ in range(2):
        entorno.cliente.post(RUTA, json={"email": ANA, "barrios": ["el-ingenio"]})

    assert entorno.suscripciones()[("el-ingenio", ANA)]["estado"] == "pendiente"
    assert entorno.mensajes() == [mensaje_confirmacion(ANA, ["el-ingenio"])] * 2


# CA-01.6


def test_ca_01_6_si_falla_la_cola_responde_503_y_registra_enmascarado(entorno, caplog):
    """CA-01.6: sin cola, 503 con su mensaje y un error en el log sin el correo completo."""
    entorno.sqs.delete_queue(QueueUrl=entorno.cola_url)
    caplog.set_level(logging.INFO)

    respuesta = entorno.cliente.post(RUTA, json={"email": ANA, "barrios": ["el-ingenio"]})

    assert respuesta.status_code == 503
    assert respuesta.json() == {"mensaje": "No pudimos registrar tu suscripción. Intenta de nuevo."}
    errores = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errores and "a***@ejemplo.com" in errores[0].getMessage()
    assert ANA not in caplog.text


@pytest.mark.parametrize("tabla", [TABLA, "avisacorte-barrios"])
def test_ca_01_6_si_falla_dynamodb_responde_503(entorno, tabla):
    """CA-01.6: si falta la tabla de suscripciones o la del catálogo, 503 y nada encolado."""
    entorno.dynamodb.delete_table(TableName=tabla)

    respuesta = entorno.cliente.post(RUTA, json={"email": ANA, "barrios": ["el-ingenio"]})

    assert respuesta.status_code == 503
    assert respuesta.json() == {"mensaje": "No pudimos registrar tu suscripción. Intenta de nuevo."}
    assert entorno.mensajes() == []


# CA-01.14 a través de la ruta


def test_ca_01_14_varias_suscripciones_leen_el_catalogo_una_vez(entorno):
    """CA-01.14: varias peticiones a POST /api/suscripciones hacen un solo Scan del catálogo."""
    scans = []
    entorno.app.state.dynamodb.meta.events.register(
        "before-call.dynamodb.Scan", lambda **kwargs: scans.append(1)
    )

    for barrio in ["el-ingenio", "alameda", "granada", "no-existe"]:
        entorno.cliente.post(RUTA, json={"email": ANA, "barrios": [barrio]})

    assert len(scans) == 1
