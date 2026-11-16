import boto3
import pytest
from moto import mock_aws

from app.config import Settings
from scripts.local.inicializar import crear_tablas, main


@pytest.fixture
def dynamodb():
    with mock_aws():
        yield boto3.client("dynamodb", region_name="us-east-1")


def claves(esquema):
    return {k["AttributeName"]: k["KeyType"] for k in esquema}


def test_ca_00_9_crea_tablas_e_indices_on_demand(dynamodb):
    """CA-00.9: crea las tres tablas con claves, índices y facturación on-demand."""
    crear_tablas(dynamodb, Settings())

    barrios = dynamodb.describe_table(TableName="avisacorte-barrios")["Table"]
    assert claves(barrios["KeySchema"]) == {"barrio_id": "HASH"}

    suscripciones = dynamodb.describe_table(TableName="avisacorte-suscripciones")["Table"]
    assert claves(suscripciones["KeySchema"]) == {"barrio_id": "HASH", "email": "RANGE"}
    (por_email,) = suscripciones["GlobalSecondaryIndexes"]
    assert por_email["IndexName"] == "por-email"
    assert claves(por_email["KeySchema"]) == {"email": "HASH", "barrio_id": "RANGE"}

    cortes = dynamodb.describe_table(TableName="avisacorte-cortes")["Table"]
    assert claves(cortes["KeySchema"]) == {"corte_id": "HASH"}
    (por_mes,) = cortes["GlobalSecondaryIndexes"]
    assert por_mes["IndexName"] == "por-mes"
    assert claves(por_mes["KeySchema"]) == {"mes": "HASH", "inicio": "RANGE"}

    for tabla in (barrios, suscripciones, cortes):
        assert tabla["BillingModeSummary"]["BillingMode"] == "PAY_PER_REQUEST"


def test_ca_00_9_crear_tablas_dos_veces_no_falla(dynamodb):
    """CA-00.9: si las tablas ya existen, el script no falla."""
    crear_tablas(dynamodb, Settings())
    crear_tablas(dynamodb, Settings())

    assert len(dynamodb.list_tables()["TableNames"]) == 3


def test_ca_00_9_script_se_niega_a_correr_fuera_de_local(monkeypatch):
    """CA-00.9: el script es solo para el entorno local; en prod las tablas las crea I03."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("COLA_AVISOS_URL", "https://sqs.us-east-1.amazonaws.com/123456789012/x")
    monkeypatch.setenv("SCHEDULER_ROL_ARN", "arn:aws:iam::123456789012:role/avisacorte/x")
    monkeypatch.setenv("PARAM_CLAVE_TOKENS", "/avisacorte/clave-tokens")
    monkeypatch.setenv("URL_PUBLICA", "https://cortes.tu-dominio.com")

    with pytest.raises(SystemExit, match="local"):
        main([])
