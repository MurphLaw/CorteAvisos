"""Panel de administración de cortes /admin (F02).

Las rutas son síncronas, como en F01: boto3 corre en el pool de hilos de FastAPI.
"""

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.acceso import NoAutorizado, OrigenNoPermitido, administrador, mismo_origen
from app.cortes import cancelable, editable
from app.fechas import mes_actual_y_siguiente, para_mostrar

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
