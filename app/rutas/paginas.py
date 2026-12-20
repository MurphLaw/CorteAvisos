"""Páginas públicas: GET /, GET /confirmar y GET /baja (F01) y la consulta de cortes (F04)."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.cortes import TEXTO_SERVICIO, en_curso, proximos
from app.fechas import mes_anterior_actual_y_siguiente, para_mostrar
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

    Solo lo usan GET /, /cortes (CA-04.9), /confirmar y /baja: las demás rutas deciden cómo
    responder. Registra la ruta sin la query string, para no dejar el token en el log.
    """
    log.error("AWS no respondió en %s: %s", request.url.path, describir_error(error))
    return _pagina(request, "servicio_no_disponible.html", 503)


def _proximos_cortes(request: Request, barrio: str | None = None) -> list[dict]:
    """Filas de la consulta pública (CA-04.1, CA-04.4, CA-04.10): una Query por-mes por cada mes
    de la ventana y el filtro en memoria. Los errores de DynamoDB se propagan."""
    estado = request.app.state
    ahora = estado.reloj()
    cortes = estado.cortes.de_los_meses(mes_anterior_actual_y_siguiente(ahora))
    return [
        {
            "corte_id": corte.corte_id,
            "servicio": TEXTO_SERVICIO[corte.servicio],
            "barrios": ", ".join(estado.catalogo.nombres(corte.barrios)),
            "inicio": para_mostrar(corte.inicio),
            "fin": para_mostrar(corte.fin),
            "en_curso": en_curso(corte, ahora),
            "descripcion": corte.descripcion,
            "fuente_url": corte.fuente_url,
        }
        for corte in proximos(cortes, ahora, barrio)
    ]


@router.get("/", response_class=HTMLResponse)
def inicio(request: Request) -> HTMLResponse:
    """Formulario de suscripción (CA-01.13) y, después, los próximos cortes (CA-04.1)."""
    try:
        comunas = request.app.state.catalogo.por_comuna()
        cortes = _proximos_cortes(request)
    except ERRORES_DE_AWS as error:
        return _no_disponible(request, error)
    horas = request.app.state.settings.horas_recordatorio
    return _pagina(
        request,
        "inicio.html",
        200,
        comunas=comunas,
        maximo=MAXIMO_BARRIOS,
        horas=horas,
        cortes=cortes,
        vacio="No hay cortes programados.",
    )


@router.get("/cortes", response_class=HTMLResponse)
def cortes_del_barrio(request: Request, barrio: str = "") -> HTMLResponse:
    """Próximos cortes de un barrio (CA-04.5). Un barrio fuera del catálogo da 200 con un aviso
    sin consultar DynamoDB (CA-04.6); sin barrio, 303 a la portada (CA-04.7)."""
    if not barrio:
        return RedirectResponse("/", status_code=303)
    catalogo = request.app.state.catalogo
    try:
        comunas = catalogo.por_comuna()
        if catalogo.faltantes([barrio]):
            # El valor recibido no se repite en la página: el selector queda sin elegir (CA-04.6).
            return _pagina(request, "cortes.html", 200, nombre_barrio=None, comunas=comunas)
        (nombre_barrio,) = catalogo.nombres([barrio])
        cortes = _proximos_cortes(request, barrio)
    except ERRORES_DE_AWS as error:
        return _no_disponible(request, error)
    vacio = f"No hay cortes programados en {nombre_barrio}."
    return _pagina(
        request,
        "cortes.html",
        200,
        nombre_barrio=nombre_barrio,
        cortes=cortes,
        vacio=vacio,
        comunas=comunas,
        barrio_actual=barrio,
    )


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
