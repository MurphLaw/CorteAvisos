import json
import logging
from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from app.horarios import (
    HorariosLocal,
    HorariosScheduler,
    arn_de_cola,
    cuando_recordar,
    programar_recordatorio,
)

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
    # CA-02.5: Scheduler lo borra al ejecutarse, así que el nombre se puede reusar (X-04).
    assert h["ActionAfterCompletion"] == "DELETE"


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


# F02-T04: recordatorios de los cortes (CA-02.5)

AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
CORTE_ID = "01JEZ5Q2M3X4Y5Z6A7B8C9D0EF"
NOMBRE = f"avisacorte-recordatorio-{CORTE_ID}"


@pytest.fixture
def scheduler():
    """Scheduler y SQS simulados, con el grupo avisacorte y la cola."""
    with mock_aws():
        sqs = boto3.client("sqs", region_name="us-east-1")
        cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
        cliente = boto3.client("scheduler", region_name="us-east-1")
        cliente.create_schedule_group(Name="avisacorte")
        horarios = HorariosScheduler(
            cliente, grupo="avisacorte", cola_arn=arn_de_cola(cola_url, "us-east-1"), rol_arn=ROL
        )
        yield cliente, horarios


def test_ca_02_5_recordatorio_horas_antes_del_inicio():
    """CA-02.5: el recordatorio es inicio − HORAS_RECORDATORIO."""
    inicio = AHORA + timedelta(days=3)
    assert cuando_recordar(inicio, 12, AHORA) == inicio - timedelta(hours=12)


def test_ca_02_5_recordatorio_con_un_minuto_de_margen_si_se_crea():
    """CA-02.5: inicio − HORAS_RECORDATORIO a 1 minuto exacto del registro sí tiene horario."""
    inicio = AHORA + timedelta(hours=12, minutes=1)
    assert cuando_recordar(inicio, 12, AHORA) == AHORA + timedelta(minutes=1)


@pytest.mark.parametrize(
    "inicio",
    [
        AHORA + timedelta(hours=12, seconds=59),
        AHORA + timedelta(hours=12),
        AHORA + timedelta(hours=2),
    ],
)
def test_ca_02_5_sin_recordatorio_si_el_inicio_esta_cerca(inicio):
    """CA-02.5: con menos de 1 minuto de margen, o ya pasado, no se crea el horario."""
    assert cuando_recordar(inicio, 12, AHORA) is None


def test_ca_02_5_horas_de_la_demo():
    """CA-02.5 (demo): con HORAS_RECORDATORIO=1 e inicio en 1 h 5 min, recuerda a los 5 min."""
    inicio = AHORA + timedelta(hours=1, minutes=5)
    assert cuando_recordar(inicio, 1, AHORA) == AHORA + timedelta(minutes=5)


def test_ca_02_5_programar_recordatorio_crea_el_horario_del_corte(scheduler):
    """CA-02.5: nombre del corte, at() en Bogotá, mensaje recordatorio y borrado al ejecutarse."""
    cliente, horarios = scheduler

    programar_recordatorio(horarios, CORTE_ID, datetime(2026, 12, 10, 1, 0, tzinfo=UTC))

    h = cliente.get_schedule(Name=NOMBRE, GroupName="avisacorte")
    assert h["ScheduleExpression"] == "at(2026-12-09T20:00:00)"
    assert h["ScheduleExpressionTimezone"] == "America/Bogota"
    assert h["Target"]["Arn"] == "arn:aws:sqs:us-east-1:123456789012:avisacorte-avisos"
    assert h["Target"]["RoleArn"] == ROL
    assert json.loads(h["Target"]["Input"]) == {
        "version": 1,
        "tipo": "recordatorio",
        "corte_id": CORTE_ID,
    }
    assert h["ActionAfterCompletion"] == "DELETE"


def test_ca_02_9_borrar_y_volver_a_crear_con_el_mismo_nombre(scheduler):
    """CA-02.9: al editar se borra el horario y se crea otro con el mismo nombre."""
    cliente, horarios = scheduler
    programar_recordatorio(horarios, CORTE_ID, datetime(2026, 12, 10, 1, 0, tzinfo=UTC))

    horarios.borrar(NOMBRE)
    programar_recordatorio(horarios, CORTE_ID, datetime(2026, 12, 11, 1, 0, tzinfo=UTC))

    h = cliente.get_schedule(Name=NOMBRE, GroupName="avisacorte")
    assert h["ScheduleExpression"] == "at(2026-12-10T20:00:00)"


def test_ca_02_11_borrar_un_horario_que_ya_no_existe_no_es_un_error(scheduler):
    """CA-02.9 y CA-02.11: si Scheduler ya lo borró al ejecutarse, borrar no falla."""
    cliente, horarios = scheduler

    horarios.borrar(NOMBRE)

    assert cliente.list_schedules(GroupName="avisacorte")["Schedules"] == []


def test_ca_02_12_otros_errores_al_borrar_se_propagan():
    """CA-02.12: un error de Scheduler distinto de "no existe" llega a la ruta (503)."""
    from botocore.exceptions import ClientError

    class SchedulerCaido:
        class exceptions:
            class ResourceNotFoundException(ClientError):
                pass

        def delete_schedule(self, **_):
            raise ClientError({"Error": {"Code": "ThrottlingException"}}, "DeleteSchedule")

    horarios = HorariosScheduler(SchedulerCaido(), grupo="avisacorte", cola_arn="x", rol_arn=ROL)
    with pytest.raises(ClientError):
        horarios.borrar(NOMBRE)


def test_ca_02_11_horarios_local_escribe_el_borrado_en_el_log(caplog):
    """CA-00.5 y CA-02.11: en local, borrar un horario solo deja una línea en el log."""
    caplog.set_level(logging.INFO)

    HorariosLocal().borrar(NOMBRE)

    assert NOMBRE in caplog.text
