import json
import logging
from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws

from app.horarios import HorariosLocal, HorariosScheduler, arn_de_cola

ROL = "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler"
MENSAJE = {"version": 1, "tipo": "recordatorio", "corte_id": "01JDPRUEBA"}


@mock_aws
def test_ca_00_6_scheduler_crea_horario_unico_en_bogota_hacia_la_cola():
    """CA-00.6: el horario queda en SCHEDULER_GRUPO, zona America/Bogota, destino la cola."""
    sqs = boto3.client("sqs", region_name="us-east-1")
    cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
    cola_arn = sqs.get_queue_attributes(QueueUrl=cola_url, AttributeNames=["QueueArn"])[
        "Attributes"
    ]["QueueArn"]
    scheduler = boto3.client("scheduler", region_name="us-east-1")
    scheduler.create_schedule_group(Name="avisacorte")
    horarios = HorariosScheduler(
        scheduler, grupo="avisacorte", cola_arn=arn_de_cola(cola_url, "us-east-1"), rol_arn=ROL
    )

    # 13:00 UTC es 08:00 en Bogotá (UTC-5).
    horarios.crear_unico(
        "avisacorte-recordatorio-01JDPRUEBA", datetime(2026, 12, 3, 13, 0, tzinfo=UTC), MENSAJE
    )

    h = scheduler.get_schedule(Name="avisacorte-recordatorio-01JDPRUEBA", GroupName="avisacorte")
    assert h["ScheduleExpression"] == "at(2026-12-03T08:00:00)"
    assert h["ScheduleExpressionTimezone"] == "America/Bogota"
    assert h["Target"]["Arn"] == cola_arn
    assert h["Target"]["RoleArn"] == ROL
    assert json.loads(h["Target"]["Input"]) == MENSAJE


def test_ca_00_6_arn_de_cola_se_deriva_de_la_url():
    """CA-00.6: el destino es el ARN de la cola, derivado de COLA_AVISOS_URL."""
    url = "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos"

    assert arn_de_cola(url, "us-east-1") == "arn:aws:sqs:us-east-1:123456789012:avisacorte-avisos"


def test_ca_00_6_rechaza_fecha_sin_zona():
    """CA-00.6 e invariante 8: las fechas llegan en UTC con zona; una fecha sin zona es un error."""
    horarios = HorariosScheduler(None, grupo="avisacorte", cola_arn="arn:x", rol_arn=ROL)

    with pytest.raises(ValueError, match="zona"):
        horarios.crear_unico("x", datetime(2026, 12, 3, 13, 0), MENSAJE)


def test_ca_00_5_horarios_local_escribe_en_el_log(caplog):
    """CA-00.5: el adaptador local escribe el horario en el log en vez de llamar a Scheduler."""
    caplog.set_level(logging.INFO)

    HorariosLocal().crear_unico(
        "avisacorte-recordatorio-01JDPRUEBA", datetime(2026, 12, 3, 13, 0, tzinfo=UTC), MENSAJE
    )

    assert "avisacorte-recordatorio-01JDPRUEBA" in caplog.text
    assert "2026-12-03T08:00:00" in caplog.text
