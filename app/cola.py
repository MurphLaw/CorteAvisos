"""Cola avisacorte-avisos: la app solo encola; la Lambda envía los correos (invariante 3)."""

import json

VERSION = 1


def mensaje_confirmacion(email: str, barrios: list[str]) -> dict:
    return {"version": VERSION, "tipo": "confirmacion", "email": email, "barrios": barrios}


def encolar(sqs, cola_url: str, mensaje: dict) -> None:
    sqs.send_message(QueueUrl=cola_url, MessageBody=json.dumps(mensaje))
