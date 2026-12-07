"""Suscripciones (pares barrio–correo) en avisacorte-suscripciones (F01).

Los errores de DynamoDB se propagan: la ruta decide qué responder (CA-01.6).
"""

import re
from datetime import UTC, datetime

PENDIENTE = "pendiente"
CONFIRMADA = "confirmada"
LARGO_MAXIMO_EMAIL = 254
# local@dominio.tld: sin espacios, una sola @, y un dominio con al menos un punto entre partes
# no vacías. No se consulta el DNS.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")


def normalizar(email: str) -> str:
    return email.strip().lower()


def email_valido(email: str) -> bool:
    return len(email) <= LARGO_MAXIMO_EMAIL and _EMAIL.match(email) is not None


def a_texto_utc(momento: datetime) -> str:
    """ISO 8601 en UTC con Z (invariante 8)."""
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Suscripciones:
    def __init__(self, dynamodb, tabla: str):
        self._dynamodb = dynamodb
        self._tabla = tabla

    def _clave(self, barrio_id: str, email: str) -> dict:
        return {"barrio_id": {"S": barrio_id}, "email": {"S": email}}

    def guardar_pendientes(self, email: str, barrios: list[str], ahora: datetime) -> None:
        """Guarda cada par como pendiente, salvo los que ya están confirmados (CA-01.5)."""
        for barrio_id in barrios:
            try:
                self._dynamodb.put_item(
                    TableName=self._tabla,
                    Item={
                        **self._clave(barrio_id, email),
                        "estado": {"S": PENDIENTE},
                        "creado_en": {"S": a_texto_utc(ahora)},
                    },
                    ConditionExpression="attribute_not_exists(email) OR estado = :pendiente",
                    ExpressionAttributeValues={":pendiente": {"S": PENDIENTE}},
                )
            except self._dynamodb.exceptions.ConditionalCheckFailedException:
                pass  # Ya estaba confirmada: no se toca.

    def confirmar(self, email: str, barrios: list[str]) -> list[str]:
        """Confirma los pares que existen y devuelve sus barrios; nunca crea pares (CA-01.8)."""
        confirmados = []
        for barrio_id in barrios:
            try:
                self._dynamodb.update_item(
                    TableName=self._tabla,
                    Key=self._clave(barrio_id, email),
                    UpdateExpression="SET estado = :confirmada",
                    ConditionExpression="attribute_exists(email)",
                    ExpressionAttributeValues={":confirmada": {"S": CONFIRMADA}},
                )
            except self._dynamodb.exceptions.ConditionalCheckFailedException:
                continue
            confirmados.append(barrio_id)
        return confirmados

    def dar_de_baja(self, email: str) -> int:
        """Borra todos los pares del correo, en cualquier estado; devuelve cuántos (CA-01.9)."""
        parametros = {
            "TableName": self._tabla,
            "IndexName": "por-email",
            "KeyConditionExpression": "email = :email",
            "ExpressionAttributeValues": {":email": {"S": email}},
            "ProjectionExpression": "barrio_id",
        }
        borradas = 0
        while True:
            pagina = self._dynamodb.query(**parametros)
            for item in pagina.get("Items", []):
                self._dynamodb.delete_item(
                    TableName=self._tabla, Key=self._clave(item["barrio_id"]["S"], email)
                )
                borradas += 1
            if "LastEvaluatedKey" not in pagina:
                return borradas
            parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]
