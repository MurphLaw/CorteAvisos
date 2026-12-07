"""Tokens de confirmación y baja (F01, CA-01.10 y CA-01.11; specs/02-arquitectura.md)."""

import base64
import hashlib
import hmac
import json
import re
from datetime import UTC, datetime, timedelta

import pytest

from app.tokens import (
    VIGENCIA_CONFIRMACION,
    TokenInvalido,
    firmar_baja,
    firmar_confirmacion,
    verificar,
)

CLAVE = b"clave-de-prueba"
OTRA_CLAVE = b"otra-clave-de-prueba"
EMAIL = "ana@ejemplo.com"
BARRIOS = ["san-fernando-viejo", "el-ingenio"]
AHORA = datetime(2026, 12, 6, 15, 30, 0, tzinfo=UTC)
BASE64URL = re.compile(r"^[A-Za-z0-9_-]+$")


def b64url(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode("ascii")


def de_b64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def firmar_carga_cruda(clave: bytes, carga: bytes) -> str:
    """Firma bytes arbitrarios con el formato del contrato, para probar cargas malformadas."""
    carga_b64 = b64url(carga)
    firma = hmac.new(clave, carga_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{carga_b64}.{b64url(firma)}"


# CA-01.11: formato e ida y vuelta


def test_ca_01_11_confirmacion_ida_y_vuelta():
    """CA-01.11: un token de confirmación devuelve propósito, correo, barrios y emisión."""
    token = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    carga = verificar(CLAVE, token, "confirmar", AHORA + timedelta(hours=1))

    assert carga.proposito == "confirmar"
    assert carga.email == EMAIL
    assert carga.barrios == BARRIOS
    assert carga.emitido == AHORA


def test_ca_01_11_baja_ida_y_vuelta():
    """CA-01.11: un token de baja devuelve propósito y correo, sin barrios ni emisión."""
    token = firmar_baja(CLAVE, EMAIL)

    carga = verificar(CLAVE, token, "baja", AHORA)

    assert carga.proposito == "baja"
    assert carga.email == EMAIL
    assert carga.barrios == []
    assert carga.emitido is None


def test_ca_01_11_formato_carga_punto_firma_en_base64url_sin_relleno():
    """CA-01.11: <carga>.<firma>, ambos base64url sin relleno; la firma es HMAC-SHA256 de la
    carga en base64url. Esta prueba fija el formato que replica la Lambda (F03)."""
    token = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    carga_b64, firma_b64 = token.split(".")
    assert BASE64URL.match(carga_b64) and BASE64URL.match(firma_b64)
    esperada = hmac.new(CLAVE, carga_b64.encode("ascii"), hashlib.sha256).digest()
    assert firma_b64 == b64url(esperada)
    assert json.loads(de_b64url(carga_b64)) == {
        "p": "confirmar",
        "e": EMAIL,
        "b": BARRIOS,
        "t": int(AHORA.timestamp()),
    }


def test_ca_01_11_carga_de_baja_solo_lleva_proposito_y_correo():
    """CA-01.11: la carga de baja es {p, e}; sin barrios ni emisión, porque no vence."""
    carga_b64, _ = firmar_baja(CLAVE, EMAIL).split(".")

    assert json.loads(de_b64url(carga_b64)) == {"p": "baja", "e": EMAIL}


def test_ca_01_11_el_token_de_baja_no_vence():
    """CA-01.11 (y CA-01.9): un token de baja sigue sirviendo años después."""
    token = firmar_baja(CLAVE, EMAIL)

    assert verificar(CLAVE, token, "baja", AHORA + timedelta(days=3650)).email == EMAIL


def test_ca_01_11_confirmacion_vale_hasta_antes_de_48_horas():
    """CA-01.11 (y CA-01.7): la confirmación vale mientras no hayan pasado 48 h."""
    token = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)
    casi = AHORA + VIGENCIA_CONFIRMACION - timedelta(seconds=1)

    assert verificar(CLAVE, token, "confirmar", casi).barrios == BARRIOS


# CA-01.10: tokens que no son válidos


@pytest.mark.parametrize("pasado", [timedelta(hours=48), timedelta(hours=49), timedelta(days=30)])
def test_ca_01_10_confirmacion_vencida(pasado):
    """CA-01.10: una confirmación con 48 h o más no es válida."""
    token = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, "confirmar", AHORA + pasado)


def test_ca_01_10_carga_alterada():
    """CA-01.10: cambiar la carga (otro correo, más barrios) invalida la firma."""
    _, firma = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA).split(".")
    otra = {"p": "confirmar", "e": "otra@ejemplo.com", "b": BARRIOS, "t": int(AHORA.timestamp())}
    alterado = f"{b64url(json.dumps(otra).encode())}.{firma}"

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, alterado, "confirmar", AHORA)


def test_ca_01_10_firma_alterada():
    """CA-01.10: cambiar un carácter de la firma invalida el token."""
    token = firmar_baja(CLAVE, EMAIL)
    ultimo = "A" if token[-1] != "A" else "B"

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token[:-1] + ultimo, "baja", AHORA)


def test_ca_01_10_firmado_con_otra_clave():
    """CA-01.10: un token firmado con otra clave no es válido."""
    token = firmar_baja(OTRA_CLAVE, EMAIL)

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, "baja", AHORA)


def test_ca_01_10_token_de_baja_no_sirve_para_confirmar():
    """CA-01.10: propósito cruzado; uno de baja (que no vence) no confirma."""
    token = firmar_baja(CLAVE, EMAIL)

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, "confirmar", AHORA)


def test_ca_01_10_token_de_confirmacion_no_sirve_para_baja():
    """CA-01.10: propósito cruzado; uno de confirmación no da de baja."""
    token = firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, "baja", AHORA)


@pytest.mark.parametrize(
    "token",
    ["", "sinpunto", "a.b.c", "!!!.???", ".", "abc.", ".abc", "ñandú.firma"],
)
def test_ca_01_10_token_malformado(token):
    """CA-01.10: un texto que no tiene la forma <carga>.<firma> no es válido."""
    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, "baja", AHORA)


@pytest.mark.parametrize(
    "carga",
    [
        b"no es json",
        b"[1, 2]",
        b'{"p": "baja"}',
        b'{"p": "baja", "e": 5}',
        b'{"p": "otro", "e": "ana@ejemplo.com"}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": "el-ingenio", "t": 1}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": [1], "t": 1}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": ["el-ingenio"]}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": ["el-ingenio"], "t": "ayer"}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": ["el-ingenio"], "t": 1796610000.5}',
        b'{"p": "confirmar", "e": "ana@ejemplo.com", "b": ["el-ingenio"], "t": true}',
        b'{"p": "confirmar", "e": "a@x.example", "b": [], "t": 100000000000000000000}',
        b'{"p": "confirmar", "e": "a@x.example", "b": [], "t": -100000000000000000000}',
        b"\xff\xfe",
    ],
    ids=[
        "no-json",
        "no-objeto",
        "sin-correo",
        "correo-no-texto",
        "proposito-desconocido",
        "barrios-no-lista",
        "barrio-no-texto",
        "sin-emision",
        "emision-no-numero",
        "emision-con-decimales",
        "emision-booleana",
        "emision-fuera-de-rango",
        "emision-negativa-fuera-de-rango",
        "no-utf8",
    ],
)
def test_ca_01_10_carga_firmada_pero_malformada(carga):
    """CA-01.10: aunque la firma cuadre, una carga sin la forma del contrato no es válida."""
    token = firmar_carga_cruda(CLAVE, carga)
    proposito = "confirmar" if b"confirmar" in carga else "baja"

    with pytest.raises(TokenInvalido):
        verificar(CLAVE, token, proposito, AHORA)
