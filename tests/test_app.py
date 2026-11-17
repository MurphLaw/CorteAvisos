import logging
from datetime import UTC, datetime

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


def test_ca_00_5_el_log_de_la_app_se_ve_en_consola():
    """CA-00.5: create_app() deja el log de app.* en INFO con un handler a consola.

    Sin esto, bajo uvicorn el log de HorariosLocal se pierde: la raíz queda en WARNING.
    """
    create_app()

    log = logging.getLogger("app")
    assert logging.getLogger("app.horarios").isEnabledFor(logging.INFO)
    assert any(isinstance(h, logging.StreamHandler) for h in log.handlers)


def test_ca_00_5_el_horario_local_sale_por_stdout(capsys):
    """CA-00.5: tras create_app(), el log de HorariosLocal llega de verdad a stdout."""
    app = create_app()

    app.state.horarios.crear_unico(
        "avisacorte-recordatorio-01JDPRUEBA",
        datetime(2026, 12, 3, 13, 0, tzinfo=UTC),
        {"version": 1, "tipo": "recordatorio", "corte_id": "01JDPRUEBA"},
    )

    salida = capsys.readouterr().out
    assert "INFO app.horarios" in salida
    assert "avisacorte-recordatorio-01JDPRUEBA" in salida


def test_ca_00_5_create_app_no_duplica_el_handler_del_log():
    """CA-00.5: crear la app varias veces no repite las líneas del log."""
    create_app()
    create_app()

    assert len(logging.getLogger("app").handlers) == 1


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
