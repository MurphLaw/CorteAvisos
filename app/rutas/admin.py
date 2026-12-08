"""Panel de administración de cortes /admin (F02).

Las rutas son síncronas, como en F01: boto3 corre en el pool de hilos de FastAPI.
"""

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.acceso import NoAutorizado, OrigenNoPermitido, administrador, mismo_origen
from app.cola import encolar, mensaje_corte
from app.cortes import PROGRAMADO, Corte, cancelable, editable, nombre_horario
from app.fechas import desde_texto_utc, mes_actual_y_siguiente, mes_de, para_mostrar
from app.formulario_corte import validar_corte
from app.horarios import cuando_recordar, programar_recordatorio
from app.logs import enmascarar
from app.ulid import nuevo_ulid

# Primero la identidad (401) y luego el origen (403), antes de leer o cambiar nada. Las rutas
# que necesitan el correo declaran administrador otra vez: FastAPI lo calcula una sola vez.
router = APIRouter(prefix="/admin", dependencies=[Depends(administrador), Depends(mismo_origen)])
plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "plantillas")
log = logging.getLogger(__name__)

SERVICIOS = {"agua": "Agua", "energia": "Energía"}
FORMULARIO_VACIO = {
    "servicio": "",
    "barrios": [],
    "inicio": "",
    "fin": "",
    "descripcion": "",
    "fuente_url": "",
}


def _mensaje(request: Request, estado: int, titulo: str, texto: str) -> HTMLResponse:
    contexto = {"titulo": titulo, "texto": texto}
    return plantillas.TemplateResponse(request, "admin_mensaje.html", contexto, status_code=estado)


async def no_autorizado(request: Request, _: NoAutorizado) -> HTMLResponse:
    """401 sin la identidad del ALB (CA-02.1). No se registra el encabezado."""
    log.warning("Petición a %s sin identidad del ALB", request.url.path)
    texto = "Entra al panel desde el enlace de AvisaCorte para iniciar sesión."
    return _mensaje(request, 401, "Necesitas iniciar sesión", texto)


async def origen_no_permitido(request: Request, _: OrigenNoPermitido) -> HTMLResponse:
    """403 a un POST que viene de otro sitio (CA-02.13)."""
    log.warning("POST a %s desde otro origen", request.url.path)
    texto = "El formulario no se envió desde el panel de AvisaCorte. No se cambió nada."
    return _mensaje(request, 403, "Petición rechazada", texto)


@router.get("", response_class=HTMLResponse)
def panel(request: Request) -> HTMLResponse:
    """Cortes del mes actual y del siguiente, y formulario de corte nuevo (CA-02.3)."""
    estado = request.app.state
    ahora = estado.reloj()
    filas = [
        {
            "corte": corte,
            "barrios": estado.catalogo.nombres(corte.barrios),
            "inicio": para_mostrar(corte.inicio),
            "fin": para_mostrar(corte.fin),
            "editable": editable(corte, ahora) is None,
            "cancelable": cancelable(corte, ahora) is None,
        }
        for corte in estado.cortes.de_los_meses(mes_actual_y_siguiente(ahora))
    ]
    contexto = {
        "filas": filas,
        "servicios": SERVICIOS,
        "comunas": estado.catalogo.por_comuna(),
        "accion": "/admin/cortes",
        "boton": "Registrar corte",
        "valores": FORMULARIO_VACIO,
        "errores": {},
    }
    return plantillas.TemplateResponse(request, "admin.html", contexto)


def _formulario(
    request: Request, estado: int, titulo: str, accion: str, valores: dict, errores: dict
) -> HTMLResponse:
    """Formulario de corte en su propia página: nuevo con errores, o de edición (CA-02.6)."""
    contexto = {
        "titulo": titulo,
        "accion": accion,
        "boton": "Guardar corte",
        "valores": valores,
        "errores": errores,
        "servicios": SERVICIOS,
        "comunas": request.app.state.catalogo.por_comuna(),
    }
    return plantillas.TemplateResponse(request, "admin_corte.html", contexto, status_code=estado)


# Todos los campos son texto opcional: FastAPI nunca responde su 422 en JSON, y la validación
# (y su mensaje en español junto al campo) es de validar_corte (CA-02.6).
Texto = Annotated[str, Form()]


@router.post("/cortes", response_class=HTMLResponse)
def registrar(
    request: Request,
    admin: Annotated[str, Depends(administrador)],
    barrios: Annotated[list[str], Form(default_factory=list)],
    servicio: Texto = "",
    inicio: Texto = "",
    fin: Texto = "",
    descripcion: Texto = "",
    fuente_url: Texto = "",
):
    """Guarda el corte, programa el recordatorio y encola el aviso (CA-02.4, CA-02.5)."""
    estado = request.app.state
    ahora = estado.reloj()
    campos = {
        "servicio": servicio,
        "barrios": barrios,
        "inicio": inicio,
        "fin": fin,
        "descripcion": descripcion,
        "fuente_url": fuente_url,
    }
    datos, errores = validar_corte(campos, estado.catalogo, ahora)
    if errores:
        return _formulario(request, 422, "Registrar un corte", "/admin/cortes", campos, errores)

    corte_id = nuevo_ulid(ahora)
    horas = estado.settings.horas_recordatorio
    cuando = cuando_recordar(desde_texto_utc(datos.inicio), horas, ahora)
    corte = Corte(
        corte_id=corte_id,
        servicio=datos.servicio,
        barrios=datos.barrios,
        inicio=datos.inicio,
        fin=datos.fin,
        descripcion=datos.descripcion,
        estado=PROGRAMADO,
        creado_por=admin,
        mes=mes_de(datos.inicio),
        fuente_url=datos.fuente_url,
        horario=nombre_horario(corte_id) if cuando else None,
    )
    # Orden de CA-02.12: guardar, horario, cola.
    estado.cortes.crear(corte)
    if cuando:
        programar_recordatorio(estado.horarios, corte_id, cuando)
    encolar(estado.sqs, estado.settings.cola_avisos_url, mensaje_corte("aviso", corte_id))
    log.info(
        "Corte %s registrado: %s en %d barrio(s), por %s",
        corte_id,
        corte.servicio,
        len(corte.barrios),
        enmascarar(admin),
    )
    return RedirectResponse("/admin", status_code=303)
