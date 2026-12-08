"""Panel de administración de cortes /admin (F02).

Las rutas son síncronas, como en F01: boto3 corre en el pool de hilos de FastAPI.
"""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.cortes import cancelable, editable
from app.fechas import mes_actual_y_siguiente, para_mostrar

router = APIRouter(prefix="/admin")
plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "plantillas")

SERVICIOS = {"agua": "Agua", "energia": "Energía"}
FORMULARIO_VACIO = {
    "servicio": "",
    "barrios": [],
    "inicio": "",
    "fin": "",
    "descripcion": "",
    "fuente_url": "",
}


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
