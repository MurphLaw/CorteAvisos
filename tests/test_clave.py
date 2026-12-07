"""Clave de los tokens: constante en local, parámetro de SSM en prod (F01, CA-01.12)."""

import boto3
import pytest
from moto import mock_aws

from app.clave import CLAVE_LOCAL, ErrorClave, leer_clave
from app.config import Settings
from app.main import create_app
from tests.conftest import CLAVE_PROD, PARAM_CLAVE, settings_prod


def test_ca_01_12_local_usa_la_clave_fija_sin_llamar_a_ssm(monkeypatch):
    """CA-01.12: con APP_ENV=local la clave es la constante y no se crea un cliente de SSM."""

    original = boto3.client

    def sin_ssm(servicio, *args, **kwargs):
        if servicio == "ssm":
            raise AssertionError("En local no se crea el cliente de SSM")
        return original(servicio, *args, **kwargs)

    monkeypatch.setattr("app.clave.boto3.client", sin_ssm)

    app = create_app(Settings())

    assert app.state.clave == CLAVE_LOCAL


def test_ca_01_12_prod_lee_el_parametro_descifrado(ssm_con_clave):
    """CA-01.12: en prod la clave es el valor descifrado del SecureString, como bytes UTF-8."""
    app = create_app(settings_prod())

    assert app.state.clave == CLAVE_PROD.encode("utf-8")


def test_ca_01_12_prod_lee_la_clave_una_sola_vez_al_arrancar(ssm_con_clave, monkeypatch):
    """CA-01.12: create_app() lee SSM una vez; después la clave no depende de SSM."""
    llamadas = []
    original = boto3.client

    def contar(servicio, *args, **kwargs):
        cliente = original(servicio, *args, **kwargs)
        if servicio == "ssm":
            get_parameter = cliente.get_parameter

            def espia(**parametros):
                llamadas.append(parametros)
                return get_parameter(**parametros)

            cliente.get_parameter = espia
        return cliente

    monkeypatch.setattr("app.clave.boto3.client", contar)

    create_app(settings_prod())

    assert llamadas == [{"Name": PARAM_CLAVE, "WithDecryption": True}]


def test_ca_01_12_prod_sin_parametro_falla_al_arrancar_nombrandolo():
    """CA-01.12: si el parámetro no existe, create_app() falla y el error lo nombra."""
    with mock_aws(), pytest.raises(ErrorClave, match="/avisacorte/otra-clave"):
        create_app(settings_prod(param_clave_tokens="/avisacorte/otra-clave"))


def test_ca_01_12_leer_clave_acepta_un_cliente_de_ssm(ssm_con_clave):
    """CA-01.12: leer_clave() usa el cliente que recibe (así lo arma create_app())."""
    assert leer_clave(settings_prod(), ssm_con_clave) == CLAVE_PROD.encode("utf-8")
