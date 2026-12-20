"""Cortes en avisacorte-cortes (F02). F04 reutiliza la lectura por el índice por-mes.

Los errores de DynamoDB se propagan: la ruta decide qué responder (CA-02.12).
"""

import re
from dataclasses import dataclass
from datetime import datetime

from app.fechas import desde_texto_utc

PROGRAMADO = "programado"
CANCELADO = "cancelado"
SERVICIOS = ("agua", "energia")
# Como se escribe cada servicio en las páginas: igual que en los correos (F03, F04).
TEXTO_SERVICIO = {"agua": "agua", "energia": "energía"}
INDICE_POR_MES = "por-mes"
# Forma de un corte_id: un ULID cumple. Lo demás no existe y no se lee (CA-02.10).
FORMA_CORTE_ID = re.compile(r"[0-9A-Z]{1,26}")


class CorteNoModificable(Exception):
    """El corte no existe o ya no está programado: la escritura condicional falló."""


@dataclass
class Corte:
    corte_id: str
    servicio: str
    barrios: list[str]
    inicio: str
    fin: str
    descripcion: str
    estado: str
    creado_por: str
    mes: str
    fuente_url: str | None = None
    horario: str | None = None


_TEXTOS = ("corte_id", "servicio", "inicio", "fin", "descripcion", "estado", "creado_por", "mes")
_OPCIONALES = ("fuente_url", "horario")


def nombre_horario(corte_id: str) -> str:
    """Nombre fijo del horario de recordatorio de un corte (CA-02.5)."""
    return f"avisacorte-recordatorio-{corte_id}"


def editable(corte: Corte, ahora: datetime) -> str | None:
    """None si se puede editar; si no, el motivo (CA-02.10)."""
    if corte.estado != PROGRAMADO:
        return "El corte está cancelado."
    if desde_texto_utc(corte.inicio) <= ahora:
        return "El corte ya empezó."
    return None


def cancelable(corte: Corte, ahora: datetime) -> str | None:
    """None si se puede cancelar; si no, el motivo (CA-02.10)."""
    if corte.estado != PROGRAMADO:
        return "El corte está cancelado."
    if desde_texto_utc(corte.fin) <= ahora:
        return "El corte ya terminó."
    return None


def en_curso(corte: Corte, ahora: datetime) -> bool:
    """Ya empezó y todavía no termina (CA-04.1)."""
    return desde_texto_utc(corte.inicio) <= ahora < desde_texto_utc(corte.fin)


def proximos(cortes: list[Corte], ahora: datetime, barrio: str | None = None) -> list[Corte]:
    """Los cortes de la consulta pública (CA-04.1, CA-04.5): programados, con el fin todavía por
    venir y, si se pide, con ese barrio. Ordenados por inicio y, si empatan, por corte_id."""
    elegidos = [
        c
        for c in cortes
        if c.estado == PROGRAMADO
        and desde_texto_utc(c.fin) > ahora
        and (barrio is None or barrio in c.barrios)
    ]
    # El texto UTC de formato fijo ordena igual que el tiempo (02-arquitectura.md).
    return sorted(elegidos, key=lambda c: (c.inicio, c.corte_id))


def _a_item(corte: Corte) -> dict:
    item = {nombre: {"S": getattr(corte, nombre)} for nombre in _TEXTOS}
    item["barrios"] = {"L": [{"S": b} for b in corte.barrios]}
    for nombre in _OPCIONALES:
        if getattr(corte, nombre) is not None:
            item[nombre] = {"S": getattr(corte, nombre)}
    return item


def _de_item(item: dict) -> Corte:
    valores = {nombre: item[nombre]["S"] for nombre in _TEXTOS}
    valores |= {nombre: item[nombre]["S"] for nombre in _OPCIONALES if nombre in item}
    return Corte(barrios=[b["S"] for b in item["barrios"]["L"]], **valores)


class Cortes:
    def __init__(self, dynamodb, tabla: str):
        self._dynamodb = dynamodb
        self._tabla = tabla

    def _clave(self, corte_id: str) -> dict:
        return {"corte_id": {"S": corte_id}}

    def crear(self, corte: Corte) -> None:
        """Guarda un corte nuevo; nunca reemplaza uno existente."""
        self._dynamodb.put_item(
            TableName=self._tabla,
            Item=_a_item(corte),
            ConditionExpression="attribute_not_exists(corte_id)",
        )

    def obtener(self, corte_id: str) -> Corte | None:
        """El corte, o None si no existe. Un corte_id con otra forma no se lee: DynamoDB
        rechaza claves de más de 2048 bytes con un error, y eso sería un 503."""
        if not FORMA_CORTE_ID.fullmatch(corte_id):
            return None
        respuesta = self._dynamodb.get_item(
            TableName=self._tabla, Key=self._clave(corte_id), ConsistentRead=True
        )
        return _de_item(respuesta["Item"]) if "Item" in respuesta else None

    def reemplazar(self, corte: Corte) -> None:
        """Escribe el corte completo solo si sigue programado (CA-02.9, CA-02.10)."""
        try:
            self._dynamodb.put_item(
                TableName=self._tabla,
                Item=_a_item(corte),
                ConditionExpression="estado = :programado",
                ExpressionAttributeValues={":programado": {"S": PROGRAMADO}},
            )
        except self._dynamodb.exceptions.ConditionalCheckFailedException as error:
            raise CorteNoModificable(corte.corte_id) from error

    def cancelar(self, corte_id: str) -> None:
        """Pasa el corte a cancelado solo si sigue programado (CA-02.11, CA-02.10)."""
        try:
            self._dynamodb.update_item(
                TableName=self._tabla,
                Key=self._clave(corte_id),
                UpdateExpression="SET estado = :cancelado",
                ConditionExpression="estado = :programado",
                ExpressionAttributeValues={
                    ":cancelado": {"S": CANCELADO},
                    ":programado": {"S": PROGRAMADO},
                },
            )
        except self._dynamodb.exceptions.ConditionalCheckFailedException as error:
            raise CorteNoModificable(corte_id) from error

    def de_los_meses(self, meses: list[str]) -> list[Corte]:
        """Cortes de esos meses por el índice por-mes, ordenados por inicio (CA-02.3)."""
        cortes = []
        for mes in meses:
            parametros = {
                "TableName": self._tabla,
                "IndexName": INDICE_POR_MES,
                "KeyConditionExpression": "mes = :mes",
                "ExpressionAttributeValues": {":mes": {"S": mes}},
            }
            while True:
                pagina = self._dynamodb.query(**parametros)
                cortes += [_de_item(item) for item in pagina.get("Items", [])]
                if "LastEvaluatedKey" not in pagina:
                    break
                parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]
        return sorted(cortes, key=lambda c: c.inicio)
