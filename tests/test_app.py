import pytest
from pydantic import ValidationError

from app.config import Settings
from app.horarios import HorariosLocal, HorariosScheduler
from app.main import create_app


def test_ca_00_4_create_app_local_con_valores_por_defecto():
    """CA-00.4: con APP_ENV=local y sin más variables, create_app() arranca con valores locales."""
    app = create_app()

    s = app.state.settings
    assert s.app_env == "local"
    assert s.tabla_barrios == "avisacorte-barrios"
    assert s.tabla_suscripciones == "avisacorte-suscripciones"
    assert s.tabla_cortes == "avisacorte-cortes"
    assert s.dynamodb_endpoint == "http://localhost:8000"
    assert s.sqs_endpoint == "http://localhost:9324"
    assert s.horas_recordatorio == 12


def test_ca_00_5_local_usa_horarios_local():
    """CA-00.5: con APP_ENV=local, create_app() elige el adaptador de horarios local."""
    app = create_app()

    assert isinstance(app.state.horarios, HorariosLocal)


def test_ca_00_5_prod_usa_horarios_scheduler():
    """CA-00.5: con APP_ENV=prod, create_app() elige el adaptador de EventBridge Scheduler."""
    app = create_app(
        Settings(
            app_env="prod",
            cola_avisos_url="https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
            scheduler_rol_arn="arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler",
            param_clave_tokens="/avisacorte/clave-tokens",
            url_publica="https://cortes.tu-dominio.com",
        )
    )

    horarios = app.state.horarios
    assert isinstance(horarios, HorariosScheduler)
    assert horarios.cola_arn == "arn:aws:sqs:us-east-1:123456789012:avisacorte-avisos"
    assert horarios.grupo == "avisacorte"


def test_ca_00_3_create_app_en_prod_sin_cola_falla_al_arrancar(monkeypatch):
    """CA-00.3: con APP_ENV=prod y sin COLA_AVISOS_URL, create_app() falla nombrándola."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("SCHEDULER_ROL_ARN", "arn:aws:iam::123456789012:role/avisacorte/x")
    monkeypatch.setenv("PARAM_CLAVE_TOKENS", "/avisacorte/clave-tokens")
    monkeypatch.setenv("URL_PUBLICA", "https://cortes.tu-dominio.com")

    with pytest.raises(ValidationError, match="COLA_AVISOS_URL"):
        create_app()
