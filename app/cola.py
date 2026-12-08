"""Cola avisacorte-avisos: la app solo encola; la Lambda envía los correos (invariante 3)."""

import json

VERSION = 1


def mensaje_confirmacion(email: str, barrios: list[str]) -> dict:
    return {"version": VERSION, "tipo": "confirmacion", "email": email, "barrios": barrios}


TIPOS_DE_CORTE = ("aviso", "recordatorio", "cancelacion")


def mensaje_corte(tipo: str, corte_id: str) -> dict:
    """aviso, recordatorio o cancelacion de un corte (F02)."""
    if tipo not in TIPOS_DE_CORTE:
        raise ValueError(f"Tipo de mensaje de corte desconocido: {tipo}")
    return {"version": VERSION, "tipo": tipo, "corte_id": corte_id}


def encolar(sqs, cola_url: str, mensaje: dict) -> None:
    sqs.send_message(QueueUrl=cola_url, MessageBody=json.dumps(mensaje))
