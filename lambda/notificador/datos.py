"""Lo que la Lambda lee de DynamoDB (F03): cortes, suscripciones confirmadas y nombres de barrios.

Solo lectura, con el cliente de bajo nivel como en app/, y sin Scan (CA-03.4): el corte por
su clave, los barrios por clave en grupos y las suscripciones con Query por barrio_id.
"""

from dataclasses import dataclass

CONFIRMADA = "confirmada"
_LOTE_BATCH_GET = 100  # máximo de claves por BatchGetItem
_INTENTOS_BATCH_GET = 5


@dataclass(frozen=True)
class Corte:
    """Los campos de avisacorte-cortes que usan los correos. Fechas en UTC (invariante 8)."""

    corte_id: str
    servicio: str
    barrios: list[str]
    inicio: str
    fin: str
    descripcion: str
    estado: str
    fuente_url: str | None = None


def obtener_corte(dynamodb, tabla: str, corte_id: str) -> Corte | None:
    """El corte, o None si no existe. Lectura consistente: el mensaje puede llegar justo
    después de que la app escribe el corte."""
    respuesta = dynamodb.get_item(
        TableName=tabla, Key={"corte_id": {"S": corte_id}}, ConsistentRead=True
    )
    item = respuesta.get("Item")
    if item is None:
        return None
    return Corte(
        corte_id=item["corte_id"]["S"],
        servicio=item["servicio"]["S"],
        barrios=[b["S"] for b in item["barrios"]["L"]],
        inicio=item["inicio"]["S"],
        fin=item["fin"]["S"],
        descripcion=item["descripcion"]["S"],
        estado=item["estado"]["S"],
        fuente_url=item["fuente_url"]["S"] if "fuente_url" in item else None,
    )


def _leer_grupo(dynamodb, tabla: str, ids: list[str]) -> dict[str, str]:
    """barrio_id → nombre de un grupo de hasta 100 barrios, reintentando UnprocessedKeys."""
    pedido = {
        "Keys": [{"barrio_id": {"S": barrio_id}} for barrio_id in ids],
        "ProjectionExpression": "barrio_id, nombre",
    }
    nombres = {}
    for _ in range(_INTENTOS_BATCH_GET):
        respuesta = dynamodb.batch_get_item(RequestItems={tabla: pedido})
        for item in respuesta.get("Responses", {}).get(tabla, []):
            nombres[item["barrio_id"]["S"]] = item["nombre"]["S"]
        pendiente = respuesta.get("UnprocessedKeys", {}).get(tabla)
        if not pendiente or not pendiente.get("Keys"):
            return nombres
        pedido = pendiente
    raise RuntimeError(f"BatchGetItem dejó claves sin procesar en {tabla}")


def nombres_de_barrios(dynamodb, tabla: str, ids: list[str]) -> list[str]:
    """Nombres en el orden de `ids`; un barrio que ya no está en el catálogo muestra su id."""
    nombres: dict[str, str] = {}
    for inicio in range(0, len(ids), _LOTE_BATCH_GET):
        nombres |= _leer_grupo(dynamodb, tabla, ids[inicio : inicio + _LOTE_BATCH_GET])
    return [nombres.get(barrio_id, barrio_id) for barrio_id in ids]


def confirmados(dynamodb, tabla: str, barrio_id: str) -> list[str]:
    """Correos con suscripción confirmada en el barrio: Query por barrio_id, paginado."""
    parametros = {
        "TableName": tabla,
        "KeyConditionExpression": "barrio_id = :barrio",
        "FilterExpression": "estado = :confirmada",
        "ProjectionExpression": "email",
        "ExpressionAttributeValues": {
            ":barrio": {"S": barrio_id},
            ":confirmada": {"S": CONFIRMADA},
        },
    }
    correos = []
    while True:
        pagina = dynamodb.query(**parametros)
        correos += [item["email"]["S"] for item in pagina.get("Items", [])]
        if "LastEvaluatedKey" not in pagina:
            return correos
        parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]
