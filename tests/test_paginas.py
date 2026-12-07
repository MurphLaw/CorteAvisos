"""GET /confirmar y GET /baja (F01, CA-01.7 a CA-01.10)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.suscripciones import CONFIRMADA, PENDIENTE
from app.tokens import firmar_baja, firmar_confirmacion
from tests.conftest import ANA, CLAVE_PROD

CLAVE = CLAVE_PROD.encode("utf-8")
LUIS = "luis@ejemplo.com"
INVALIDO = "El enlace no es válido"


def token_confirmacion(email, barrios, hace=timedelta(minutes=5), clave=CLAVE):
    return firmar_confirmacion(clave, email, barrios, datetime.now(UTC) - hace)


def estados(entorno) -> dict[tuple[str, str], str]:
    return {clave: s["estado"] for clave, s in entorno.suscripciones().items()}


def guardar(entorno, email, barrios):
    entorno.app.state.suscripciones.guardar_pendientes(email, barrios, datetime.now(UTC))


# CA-01.7


def test_ca_01_7_confirma_los_barrios_del_token_y_los_nombra(entorno):
    """CA-01.7: con un token vigente, pasan a confirmada las suscripciones del correo en los
    barrios del token, y la página de éxito nombra esos barrios."""
    guardar(entorno, ANA, ["el-ingenio", "alameda"])
    guardar(entorno, LUIS, ["el-ingenio"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"])}
    )

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "El Ingenio" in respuesta.text
    assert "Alameda" not in respuesta.text
    assert estados(entorno) == {
        ("el-ingenio", ANA): CONFIRMADA,
        ("alameda", ANA): PENDIENTE,
        ("el-ingenio", LUIS): PENDIENTE,
    }


def test_ca_01_7_abrir_el_enlace_otra_vez_da_el_mismo_resultado(entorno):
    """CA-01.7: el mismo enlace, abierto dos veces, responde igual."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = token_confirmacion(ANA, ["el-ingenio"])

    primera = entorno.cliente.get("/confirmar", params={"token": token})
    segunda = entorno.cliente.get("/confirmar", params={"token": token})

    assert (primera.status_code, primera.text) == (segunda.status_code, segunda.text)
    assert segunda.status_code == 200
    assert estados(entorno) == {("el-ingenio", ANA): CONFIRMADA}


def test_ca_01_7_vale_casi_48_horas_despues(entorno):
    """CA-01.7: un token emitido hace 47 h todavía confirma."""
    guardar(entorno, ANA, ["el-ingenio"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"], timedelta(hours=47))}
    )

    assert respuesta.status_code == 200


# CA-01.8


def test_ca_01_8_sin_suscripciones_da_404_y_no_crea_nada(entorno):
    """CA-01.8: si las suscripciones del token ya no existen, 404 y nada se crea."""
    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"])}
    )

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "suscríbete de nuevo" in respuesta.text.lower()
    assert entorno.suscripciones() == {}


def test_ca_01_8_confirma_las_que_existen_e_ignora_las_demas(entorno):
    """CA-01.8: con solo algunas existentes, confirma esas, no crea las otras y nombra solo
    las confirmadas."""
    guardar(entorno, ANA, ["alameda"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio", "alameda"])}
    )

    assert respuesta.status_code == 200
    assert "Alameda" in respuesta.text
    assert "El Ingenio" not in respuesta.text
    assert estados(entorno) == {("alameda", ANA): CONFIRMADA}


def test_ca_01_8_despues_de_una_baja_el_enlace_de_confirmacion_no_recrea(entorno):
    """CA-01.8: confirmar después de darse de baja no vuelve a suscribir."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = token_confirmacion(ANA, ["el-ingenio"])
    entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, ANA)})

    respuesta = entorno.cliente.get("/confirmar", params={"token": token})

    assert respuesta.status_code == 404
    assert entorno.suscripciones() == {}


# CA-01.9


def test_ca_01_9_borra_todas_las_del_correo_en_cualquier_estado(entorno):
    """CA-01.9: la baja elimina todas las suscripciones del correo y solo esas."""
    guardar(entorno, ANA, ["el-ingenio", "alameda", "granada"])
    entorno.app.state.suscripciones.confirmar(ANA, ["el-ingenio"])
    guardar(entorno, LUIS, ["el-ingenio"])

    respuesta = entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, ANA)})

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "Te diste de baja" in respuesta.text
    assert estados(entorno) == {("el-ingenio", LUIS): PENDIENTE}


def test_ca_01_9_repetir_la_baja_o_sin_suscripciones_da_la_misma_pagina(entorno):
    """CA-01.9: abrir la baja otra vez, o con un correo sin suscripciones, da la misma página."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = firmar_baja(CLAVE, ANA)

    primera = entorno.cliente.get("/baja", params={"token": token})
    segunda = entorno.cliente.get("/baja", params={"token": token})
    sin_nada = entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, LUIS)})

    assert primera.status_code == segunda.status_code == sin_nada.status_code == 200
    assert primera.text == segunda.text == sin_nada.text


# CA-01.10


def casos_invalidos():
    otra = b"otra-clave"
    return [
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"], timedelta(hours=48))),
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"]) + "x"),
        ("/confirmar", firmar_baja(CLAVE, ANA)),
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"], clave=otra)),
        ("/confirmar", "no-es-un-token"),
        ("/confirmar", ""),
        ("/confirmar", None),
        ("/baja", token_confirmacion(ANA, ["el-ingenio"])),
        ("/baja", firmar_baja(otra, ANA)),
        ("/baja", firmar_baja(CLAVE, ANA)[:-2]),
        ("/baja", ""),
        ("/baja", None),
    ]


IDS = [
    "confirmar-vencido",
    "confirmar-alterado",
    "confirmar-con-token-de-baja",
    "confirmar-otra-clave",
    "confirmar-malformado",
    "confirmar-vacio",
    "confirmar-sin-token",
    "baja-con-token-de-confirmacion",
    "baja-otra-clave",
    "baja-recortado",
    "baja-vacio",
    "baja-sin-token",
]


@pytest.mark.parametrize("indice", range(len(IDS)), ids=IDS)
def test_ca_01_10_enlace_invalido_da_400_y_no_cambia_nada(entorno, indice):
    """CA-01.10: token alterado, vencido, de otro propósito, de otra clave o ausente: 400 con
    la página de enlace inválido, y las suscripciones no cambian."""
    ruta, token = casos_invalidos()[indice]
    guardar(entorno, ANA, ["el-ingenio", "alameda"])
    antes = entorno.suscripciones()

    respuesta = entorno.cliente.get(ruta, params={} if token is None else {"token": token})

    assert respuesta.status_code == 400
    assert respuesta.headers["content-type"].startswith("text/html")
    assert INVALIDO in respuesta.text
    assert entorno.suscripciones() == antes
