"""Páginas públicas de F01: GET /, GET /confirmar y GET /baja (CA-01.7 a CA-01.10, CA-01.13)."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.logs import enmascarar
from app.rutas.errores import describir_error
from app.rutas.suscripciones import MAXIMO_BARRIOS
from app.tokens import BAJA, CONFIRMAR, TokenInvalido, verificar

router = APIRouter()
plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "plantillas")
log = logging.getLogger(__name__)
ERRORES_DE_AWS = (BotoCoreError, ClientError)


def _pagina(request: Request, nombre: str, estado: int, **contexto) -> HTMLResponse:
    return plantillas.TemplateResponse(request, nombre, contexto, status_code=estado)


def _no_disponible(request: Request, error: Exception) -> HTMLResponse:
    """503 en español si AWS falla en una página pública (CA-01.17).

    Solo lo usan GET /, /confirmar y /baja: las demás rutas deciden cómo responder. Registra la
    ruta sin la query string, para no dejar el token en el log.
    """
    log.error("AWS no respondió en %s: %s", request.url.path, describir_error(error))
    return _pagina(request, "servicio_no_disponible.html", 503)


@router.get("/", response_class=HTMLResponse)
def inicio(request: Request) -> HTMLResponse:
    """Formulario de suscripción (CA-01.13). F04 agrega aquí los próximos cortes."""
    try:
        comunas = request.app.state.catalogo.por_comuna()
    except ERRORES_DE_AWS as error:
        return _no_disponible(request, error)
    horas = request.app.state.settings.horas_recordatorio
    return _pagina(request, "inicio.html", 200, comunas=comunas, maximo=MAXIMO_BARRIOS, horas=horas)


# token es opcional: si falta, se muestra la página de enlace inválido y no el 422 de FastAPI.
@router.get("/confirmar", response_class=HTMLResponse)
def confirmar(request: Request, token: str = "") -> HTMLResponse:
    estado = request.app.state
    try:
        carga = verificar(estado.clave, token, CONFIRMAR, datetime.now(UTC))
    except TokenInvalido:
        return _pagina(request, "enlace_invalido.html", 400)

    try:
        confirmados = estado.suscripciones.confirmar(carga.email, carga.barrios)
        nombres = estado.catalogo.nombres(confirmados) if confirmados else []
    except ERRORES_DE_AWS as error:
        return _no_disponible(request, error)
    if not confirmados:
        return _pagina(request, "sin_suscripciones.html", 404)
    log.info(
        "Confirmada la suscripción de %s en %d barrio(s)", enmascarar(carga.email), len(confirmados)
    )
    return _pagina(request, "confirmada.html", 200, barrios=nombres)


@router.get("/baja", response_class=HTMLResponse)
def baja(request: Request, token: str = "") -> HTMLResponse:
    estado = request.app.state
    try:
        carga = verificar(estado.clave, token, BAJA, datetime.now(UTC))
    except TokenInvalido:
        return _pagina(request, "enlace_invalido.html", 400)

    try:
        borradas = estado.suscripciones.dar_de_baja(carga.email)
    except ERRORES_DE_AWS as error:
        return _no_disponible(request, error)
    log.info("Baja de %s: %d suscripción(es) borradas", enmascarar(carga.email), borradas)
    return _pagina(request, "baja.html", 200)
