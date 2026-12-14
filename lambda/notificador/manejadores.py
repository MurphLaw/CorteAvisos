"""Manejadores de los mensajes de la cola avisacorte-avisos (F03).

Cada manejador recibe el mensaje ya validado en su forma general (JSON, version y tipo) y las
Dependencias. Si le falta un campo del contrato lanza MensajeInvalido (CA-03.2).
"""


class MensajeInvalido(Exception):
    """El mensaje no cumple el contrato de specs/02-arquitectura.md; el texto es el motivo."""
