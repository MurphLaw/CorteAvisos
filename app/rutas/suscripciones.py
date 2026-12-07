"""POST /api/suscripciones (F01, CA-01.1 a CA-01.6)."""

import logging
from datetime import UTC, datetime

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.cola import encolar, mensaje_confirmacion
from app.logs import enmascarar
from app.rutas.errores import codigo_de_error
from app.suscripciones import email_valido, normalizar

router = APIRouter()
log = logging.getLogger(__name__)

MAXIMO_BARRIOS = 5
# El motivo de un 422 nombra los barrios desconocidos, pero no repite entradas largas.
LARGO_MAXIMO_EN_MOTIVO = 40
NO_PUDIMOS = "No pudimos registrar tu suscripción. Intenta de nuevo."


class SolicitudSuscripcion(BaseModel):
    email: str
    barrios: list[str]


def _recortar(texto: str) -> str:
    if len(texto) <= LARGO_MAXIMO_EN_MOTIVO:
        return texto
    return texto[:LARGO_MAXIMO_EN_MOTIVO] + "…"


def _respuesta(estado: int, mensaje: str) -> JSONResponse:
    return JSONResponse(status_code=estado, content={"mensaje": mensaje})


@router.post("/api/suscripciones")
def suscribir(solicitud: SolicitudSuscripcion, request: Request) -> JSONResponse:
    estado = request.app.state
    email = normalizar(solicitud.email)
    # Sin repetidos y en el orden recibido; el límite se cuenta después (CA-01.3).
    barrios = list(dict.fromkeys(solicitud.barrios))

    if not email_valido(email):
        return _respuesta(422, "El correo no tiene un formato válido.")
    if not barrios:
        return _respuesta(422, "Elige al menos un barrio.")
    if len(barrios) > MAXIMO_BARRIOS:
        return _respuesta(422, f"Puedes elegir hasta {MAXIMO_BARRIOS} barrios por envío.")

    try:
        faltantes = estado.catalogo.faltantes(barrios)
        if faltantes:
            return _respuesta(
                422,
                f"Estos barrios no están en el catálogo: {', '.join(map(_recortar, faltantes))}.",
            )
        estado.suscripciones.guardar_pendientes(email, barrios, datetime.now(UTC))
        encolar(estado.sqs, estado.settings.cola_avisos_url, mensaje_confirmacion(email, barrios))
    except (BotoCoreError, ClientError) as error:
        log.error(
            "No se pudo registrar la suscripción de %s: %s",
            enmascarar(email),
            codigo_de_error(error),
        )
        return _respuesta(503, NO_PUDIMOS)

    log.info("Suscripción pendiente de %s en %d barrio(s)", enmascarar(email), len(barrios))
    return _respuesta(202, "Revisa tu correo")
