"""Puerto de horarios únicos (recordatorios). Local: log. AWS: EventBridge Scheduler."""

import json
import logging
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import urlparse

from app.cola import mensaje_corte
from app.cortes import nombre_horario
from app.fechas import HORA_COLOMBIA

ZONA = "America/Bogota"
# Scheduler necesita un momento futuro; con menos margen el horario podría no dispararse.
MARGEN_MINIMO = timedelta(minutes=1)

log = logging.getLogger(__name__)


class Horarios(Protocol):
    def crear_unico(self, nombre: str, cuando_utc: datetime, mensaje: dict) -> None: ...

    def borrar(self, nombre: str) -> None: ...


def a_hora_colombia(cuando_utc: datetime) -> str:
    if cuando_utc.tzinfo is None:
        raise ValueError("La fecha del horario debe tener zona (UTC)")
    return cuando_utc.astimezone(HORA_COLOMBIA).strftime("%Y-%m-%dT%H:%M:%S")


def cuando_recordar(inicio_utc: datetime, horas: int, ahora: datetime) -> datetime | None:
    """inicio − horas, o None si falta menos de 1 minuto para ese momento (CA-02.5)."""
    momento = inicio_utc - timedelta(hours=horas)
    return momento if momento >= ahora + MARGEN_MINIMO else None


def programar_recordatorio(horarios: Horarios, corte_id: str, cuando_utc: datetime) -> None:
    """Horario único del corte con el mensaje recordatorio hacia la cola (CA-02.5)."""
    horarios.crear_unico(
        nombre_horario(corte_id), cuando_utc, mensaje_corte("recordatorio", corte_id)
    )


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

    def borrar(self, nombre: str) -> None:
        log.info("Horario local %s borrado", nombre)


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
            # Se borra al ejecutarse: así el nombre del corte se puede reusar al editar (X-04).
            ActionAfterCompletion="DELETE",
        )

    def borrar(self, nombre: str) -> None:
        """Borra el horario; si ya no existe (se ejecutó o nunca se creó), no es un error."""
        try:
            self.cliente.delete_schedule(Name=nombre, GroupName=self.grupo)
        except self.cliente.exceptions.ResourceNotFoundException:
            pass
