"""CA-03.13: la copia de tokens de la Lambda y la de la app producen y aceptan los mismos tokens.

Las dos copias existen porque la Lambda no puede importar app/ (CA-00.8, CA-00.17). Si una
cambia sin la otra, estas pruebas fallan.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app import tokens as tokens_app
from notificador import tokens as tokens_lambda

CLAVE = b"clave-de-prueba-interoperabilidad"
OTRA_CLAVE = b"otra-clave-de-prueba"
AHORA = datetime(2026, 12, 13, 15, 0, 0, tzinfo=UTC)
EMAIL = "ana@ejemplo.com"
BARRIOS = ["san-fernando", "el-ingenio"]

COPIAS = [
    pytest.param(tokens_lambda, tokens_app, id="firma-lambda-verifica-app"),
    pytest.param(tokens_app, tokens_lambda, id="firma-app-verifica-lambda"),
]


@pytest.mark.parametrize(("firma", "verifica"), COPIAS)
def test_ca_03_13_confirmar_se_acepta_en_la_otra_copia(firma, verifica):
    """CA-03.13: un token confirmar firmado por una copia lo verifica la otra, con sus datos."""
    token = firma.firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    carga = verifica.verificar(CLAVE, token, verifica.CONFIRMAR, AHORA + timedelta(hours=1))

    assert carga.proposito == "confirmar"
    assert carga.email == EMAIL
    assert carga.barrios == BARRIOS
    assert carga.emitido == AHORA


@pytest.mark.parametrize(("firma", "verifica"), COPIAS)
def test_ca_03_13_baja_se_acepta_en_la_otra_copia(firma, verifica):
    """CA-03.13: un token baja firmado por una copia lo verifica la otra, con el correo."""
    token = firma.firmar_baja(CLAVE, EMAIL)

    carga = verifica.verificar(CLAVE, token, verifica.BAJA, AHORA)

    assert carga.proposito == "baja"
    assert carga.email == EMAIL
    assert carga.barrios == []


@pytest.mark.parametrize(("firma", "verifica"), COPIAS)
def test_ca_03_13_otra_clave_no_se_acepta(firma, verifica):
    """CA-03.13: un token firmado con otra clave no se acepta en la otra copia."""
    confirmar = firma.firmar_confirmacion(OTRA_CLAVE, EMAIL, BARRIOS, AHORA)
    baja = firma.firmar_baja(OTRA_CLAVE, EMAIL)

    with pytest.raises(verifica.TokenInvalido):
        verifica.verificar(CLAVE, confirmar, verifica.CONFIRMAR, AHORA)
    with pytest.raises(verifica.TokenInvalido):
        verifica.verificar(CLAVE, baja, verifica.BAJA, AHORA)


def test_ca_03_13_las_dos_copias_firman_lo_mismo():
    """CA-03.13: con la misma clave y los mismos datos, las dos copias producen el mismo token."""
    assert tokens_lambda.firmar_confirmacion(
        CLAVE, EMAIL, BARRIOS, AHORA
    ) == tokens_app.firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)
    assert tokens_lambda.firmar_baja(CLAVE, EMAIL) == tokens_app.firmar_baja(CLAVE, EMAIL)


def test_ca_03_13_misma_vigencia_de_confirmacion():
    """CA-03.13: las dos copias vencen el token confirmar a las 48 horas."""
    assert tokens_lambda.VIGENCIA_CONFIRMACION == tokens_app.VIGENCIA_CONFIRMACION
    token = tokens_lambda.firmar_confirmacion(CLAVE, EMAIL, BARRIOS, AHORA)

    with pytest.raises(tokens_app.TokenInvalido):
        tokens_app.verificar(CLAVE, token, tokens_app.CONFIRMAR, AHORA + timedelta(hours=48))
