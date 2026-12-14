"""Manejadores de los mensajes de la cola avisacorte-avisos (F03).

Cada manejador recibe el mensaje ya validado en su forma general (JSON, version y tipo) y las
Dependencias. Si le falta un campo del contrato lanza MensajeInvalido (CA-03.2).
"""

import logging

from notificador.correo import enmascarar
from notificador.datos import nombres_de_barrios
from notificador.dependencias import Dependencias
from notificador.textos import correo_confirmacion
from notificador.tokens import firmar_confirmacion

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


class MensajeInvalido(Exception):
    """El mensaje no cumple el contrato de specs/02-arquitectura.md; el texto es el motivo."""


def _texto(mensaje: dict, campo: str) -> str:
    valor = mensaje.get(campo)
    if not isinstance(valor, str) or not valor:
        raise MensajeInvalido(f"falta {campo} o no es texto")
    return valor


def _lista_de_textos(mensaje: dict, campo: str) -> list[str]:
    valor = mensaje.get(campo)
    if not isinstance(valor, list) or not valor or not all(isinstance(v, str) for v in valor):
        raise MensajeInvalido(f"{campo} debe ser una lista no vacía de textos")
    return valor


def _enviar(deps: Dependencias, email: str, asunto: str, texto: str, plantilla: str) -> None:
    """Envía respetando el ritmo (CA-03.12) y deja la línea de "correos enviados" (CA-03.16)."""
    deps.ritmo.esperar_turno()
    deps.correo.enviar(email, asunto, texto)
    log.info("Correo %s enviado a %s", plantilla, enmascarar(email))


def confirmacion(mensaje: dict, deps: Dependencias) -> None:
    """Correo con el enlace de confirmación, firmado en el momento del envío (CA-03.3)."""
    email = _texto(mensaje, "email")
    barrios = _lista_de_textos(mensaje, "barrios")
    nombres = nombres_de_barrios(deps.dynamodb, deps.tabla_barrios, barrios)
    token = firmar_confirmacion(deps.clave, email, barrios, deps.reloj())
    asunto, texto = correo_confirmacion(nombres, f"{deps.url_publica}/confirmar?token={token}")
    _enviar(deps, email, asunto, texto, "confirmacion")
