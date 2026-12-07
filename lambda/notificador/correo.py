"""Puerto de correo. Solo existe en la Lambda, el único componente que llama a SES (invariante 3).

Local: escribe el correo en el log (lo ve la consola de notificador-local). AWS: SES.
"""

import logging
import os
from typing import Protocol

import boto3

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


class Correo(Protocol):
    def enviar(self, destinatario: str, asunto: str, texto: str) -> None: ...


def enmascarar(correo: str) -> str:
    """ana@ejemplo.com → a***@ejemplo.com (CA-01.15)."""
    usuario, arroba, dominio = correo.partition("@")
    if not arroba or not usuario:
        return "***"
    return f"{usuario[0]}***@{dominio}"


class CorreoLocal:
    def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        log.info("Correo local para %s | %s\n%s", enmascarar(destinatario), asunto, texto)


class CorreoSES:
    def __init__(self, cliente, remitente: str):
        self.cliente = cliente
        self.remitente = remitente

    def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        self.cliente.send_email(
            Source=self.remitente,
            Destination={"ToAddresses": [destinatario]},
            Message={
                "Subject": {"Data": asunto, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": texto, "Charset": "UTF-8"}},
            },
        )


def correo_desde_entorno() -> Correo:
    if os.environ.get("APP_ENV", "prod") == "local":
        return CorreoLocal()
    remitente = os.environ.get("REMITENTE")
    if not remitente:
        raise RuntimeError("Falta la variable de entorno REMITENTE")
    region = os.environ.get("AWS_REGION", "us-east-1")
    return CorreoSES(boto3.client("ses", region_name=region), remitente)
