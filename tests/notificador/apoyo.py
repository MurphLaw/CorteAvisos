"""Datos y dobles compartidos por las pruebas de los manejadores de F03."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

AHORA = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
CLAVE = b"clave-de-prueba-de-los-manejadores"
URL_PUBLICA = "https://cortes.tu-dominio.com"
CATALOGO = (
    "barrio_id,codigo_oficial,nombre,comuna,tipo\n"
    "alameda,0901,Alameda,9,barrio\n"
    "el-ingenio,1709,El Ingenio,17,barrio\n"
    "san-fernando,1902,San Fernando,19,barrio\n"
    "tejares,1903,Tejares,19,barrio\n"
)


@dataclass
class CorreoQueGuarda:
    """Adaptador de correo de prueba: guarda los envíos y no escribe en el log."""

    enviados: list[tuple[str, str, str]] = field(default_factory=list)

    def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        self.enviados.append((destinatario, asunto, texto))


class RitmoQueCuenta:
    def __init__(self):
        self.turnos = 0

    def esperar_turno(self):
        self.turnos += 1


def registro(message_id: str, cuerpo) -> dict:
    """Un registro con el formato del evento SQS → Lambda."""
    body = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)
    return {"messageId": message_id, "body": body, "eventSource": "aws:sqs"}


def fallidos(respuesta: dict) -> list[str]:
    return [f["itemIdentifier"] for f in respuesta["batchItemFailures"]]
