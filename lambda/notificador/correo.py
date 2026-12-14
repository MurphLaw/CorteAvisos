"""Puerto de correo. Solo existe en la Lambda, el único componente que llama a SES (invariante 3).

Local: escribe el correo en el log (lo ve la consola de notificador-local). AWS: SES.
"""

import logging
import os
import time
from collections.abc import Callable, Mapping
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


def correo_desde_entorno(entorno: Mapping[str, str] | None = None) -> Correo:
    entorno = os.environ if entorno is None else entorno
    if entorno.get("APP_ENV", "prod") == "local":
        return CorreoLocal()
    remitente = entorno.get("REMITENTE")
    if not remitente:
        raise RuntimeError("Falta la variable de entorno REMITENTE")
    region = entorno.get("AWS_REGION", "us-east-1")
    return CorreoSES(boto3.client("ses", region_name=region), remitente)


class Ritmo:
    """Espacia los envíos para no superar la cuota de SES (F03, CA-03.12).

    Guarda el momento del último turno; vive mientras viva el contenedor de la Lambda, así
    que el espacio también se respeta entre invocaciones.
    """

    def __init__(
        self,
        por_segundo: float,
        reloj: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
    ):
        self.intervalo = 1 / por_segundo
        self._reloj = reloj
        self._dormir = dormir
        self._ultimo: float | None = None

    def esperar_turno(self) -> None:
        """Duerme lo que falte para que pase `intervalo` desde el turno anterior."""
        ahora = self._reloj()
        if self._ultimo is not None:
            falta = self._ultimo + self.intervalo - ahora
            if falta > 0:
                self._dormir(falta)
                ahora = self._reloj()
        self._ultimo = ahora
