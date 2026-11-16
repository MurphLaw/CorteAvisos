import pytest
from pydantic import ValidationError

from app.config import Settings

VARIABLES = [
    "APP_ENV",
    "AWS_REGION",
    "TABLA_BARRIOS",
    "TABLA_SUSCRIPCIONES",
    "TABLA_CORTES",
    "COLA_AVISOS_URL",
    "SCHEDULER_GRUPO",
    "SCHEDULER_ROL_ARN",
    "PARAM_CLAVE_TOKENS",
    "URL_PUBLICA",
    "HORAS_RECORDATORIO",
    "DYNAMODB_ENDPOINT",
    "SQS_ENDPOINT",
]

COLA_EJEMPLO = "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos"
ROL_EJEMPLO = "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler"

PROD_MINIMO = {
    "APP_ENV": "prod",
    "COLA_AVISOS_URL": COLA_EJEMPLO,
    "SCHEDULER_ROL_ARN": ROL_EJEMPLO,
    "PARAM_CLAVE_TOKENS": "/avisacorte/clave-tokens",
    "URL_PUBLICA": "https://cortes.tu-dominio.com",
}


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch):
    for nombre in VARIABLES:
        monkeypatch.delenv(nombre, raising=False)


def poner(monkeypatch, valores):
    for nombre, valor in valores.items():
        monkeypatch.setenv(nombre, valor)


def test_ca_00_2_settings_expone_variables_de_arquitectura(monkeypatch):
    """CA-00.2: cada variable de 02-arquitectura.md queda disponible con su tipo."""
    poner(
        monkeypatch,
        {
            **PROD_MINIMO,
            "AWS_REGION": "us-east-1",
            "TABLA_BARRIOS": "avisacorte-barrios",
            "TABLA_SUSCRIPCIONES": "avisacorte-suscripciones",
            "TABLA_CORTES": "avisacorte-cortes",
            "SCHEDULER_GRUPO": "avisacorte",
            "HORAS_RECORDATORIO": "2",
            "DYNAMODB_ENDPOINT": "http://dynamodb:8000",
            "SQS_ENDPOINT": "http://elasticmq:9324",
        },
    )

    s = Settings()

    assert s.app_env == "prod"
    assert s.aws_region == "us-east-1"
    assert s.tabla_barrios == "avisacorte-barrios"
    assert s.tabla_suscripciones == "avisacorte-suscripciones"
    assert s.tabla_cortes == "avisacorte-cortes"
    assert s.cola_avisos_url == COLA_EJEMPLO
    assert s.scheduler_grupo == "avisacorte"
    assert s.scheduler_rol_arn == ROL_EJEMPLO
    assert s.param_clave_tokens == "/avisacorte/clave-tokens"
    assert s.url_publica == "https://cortes.tu-dominio.com"
    assert s.horas_recordatorio == 2
    assert s.dynamodb_endpoint == "http://dynamodb:8000"
    assert s.sqs_endpoint == "http://elasticmq:9324"


def test_ca_00_2_endpoints_son_opcionales_en_prod(monkeypatch):
    """CA-00.2: DYNAMODB_ENDPOINT y SQS_ENDPOINT son opcionales."""
    poner(monkeypatch, PROD_MINIMO)

    s = Settings()

    assert s.dynamodb_endpoint is None
    assert s.sqs_endpoint is None


def test_ca_00_2_horas_recordatorio_debe_ser_entero(monkeypatch):
    """CA-00.2: HORAS_RECORDATORIO es un entero."""
    poner(monkeypatch, {"HORAS_RECORDATORIO": "doce"})

    with pytest.raises(ValidationError, match="horas_recordatorio"):
        Settings()


@pytest.mark.parametrize("valor", ["staging", "dev", ""])
def test_ca_00_2_app_env_rechaza_valor_desconocido(monkeypatch, valor):
    """CA-00.2: APP_ENV solo acepta local o prod."""
    poner(monkeypatch, {"APP_ENV": valor})

    with pytest.raises(ValidationError, match="app_env"):
        Settings()


@pytest.mark.parametrize(
    "faltante", ["COLA_AVISOS_URL", "SCHEDULER_ROL_ARN", "PARAM_CLAVE_TOKENS", "URL_PUBLICA"]
)
def test_ca_00_3_prod_sin_variable_obligatoria_falla_nombrandola(monkeypatch, faltante):
    """CA-00.3: en prod, una variable obligatoria ausente falla y se nombra."""
    poner(monkeypatch, {k: v for k, v in PROD_MINIMO.items() if k != faltante})

    with pytest.raises(ValidationError, match=faltante):
        Settings()


def test_ca_00_4_local_sin_variables_usa_valores_por_defecto():
    """CA-00.4: en local, sin variables, se usan los valores por defecto locales."""
    s = Settings()

    assert s.app_env == "local"
    assert s.aws_region == "us-east-1"
    assert s.tabla_barrios == "avisacorte-barrios"
    assert s.tabla_suscripciones == "avisacorte-suscripciones"
    assert s.tabla_cortes == "avisacorte-cortes"
    assert s.dynamodb_endpoint == "http://localhost:8000"
    assert s.sqs_endpoint == "http://localhost:9324"
    assert s.cola_avisos_url == "http://localhost:9324/000000000000/avisacorte-avisos"
    assert s.horas_recordatorio == 12
