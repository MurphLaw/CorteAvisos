"""Puerto de horarios únicos (recordatorios). Local: log. AWS: EventBridge Scheduler."""

import json
import logging
from datetime import datetime
from typing import Protocol
from urllib.parse import urlparse

from app.fechas import HORA_COLOMBIA

ZONA = "America/Bogota"

log = logging.getLogger(__name__)


class Horarios(Protocol):
    def crear_unico(self, nombre: str, cuando_utc: datetime, mensaje: dict) -> None: ...


def a_hora_colombia(cuando_utc: datetime) -> str:
    if cuando_utc.tzinfo is None:
        raise ValueError("La fecha del horario debe tener zona (UTC)")
    return cuando_utc.astimezone(HORA_COLOMBIA).strftime("%Y-%m-%dT%H:%M:%S")


def arn_de_cola(cola_url: str, region: str) -> str:
    """Deriva el ARN de la URL de la cola.

    https://sqs.<región>.amazonaws.com/<cuenta>/<nombre> → arn:aws:sqs:<región>:<cuenta>:<nombre>
    """
    cuenta, nombre = urlparse(cola_url).path.strip("/").split("/")
    return f"arn:aws:sqs:{region}:{cuenta}:{nombre}"


class HorariosLocal:
    def crear_unico(self, nombre: str, cuando_utc: datetime, mensaje: dict) -> None:
        log.info(
            "Horario local %s at(%s) %s: %s",
            nombre,
            a_hora_colombia(cuando_utc),
            ZONA,
            json.dumps(mensaje),
        )


class HorariosScheduler:
    def __init__(self, cliente, grupo: str, cola_arn: str, rol_arn: str):
        self.cliente = cliente
        self.grupo = grupo
        self.cola_arn = cola_arn
        self.rol_arn = rol_arn

    def crear_unico(self, nombre: str, cuando_utc: datetime, mensaje: dict) -> None:
        expresion = f"at({a_hora_colombia(cuando_utc)})"
        self.cliente.create_schedule(
            Name=nombre,
            GroupName=self.grupo,
            ScheduleExpression=expresion,
            ScheduleExpressionTimezone=ZONA,
            FlexibleTimeWindow={"Mode": "OFF"},
            Target={"Arn": self.cola_arn, "RoleArn": self.rol_arn, "Input": json.dumps(mensaje)},
        )
