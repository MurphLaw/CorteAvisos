"""Panel de administración de cortes /admin (F02).

Las rutas son síncronas, como en F01: boto3 corre en el pool de hilos de FastAPI.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.routing import APIRoute
from fastapi.templating import Jinja2Templates

from app.acceso import NoAutorizado, OrigenNoPermitido, administrador, mismo_origen
from app.cola import encolar, mensaje_corte
from app.cortes import (
    PROGRAMADO,
    Corte,
    CorteNoModificable,
    cancelable,
    editable,
    nombre_horario,
)
from app.fechas import (
    desde_texto_utc,
    mes_actual_y_siguiente,
    mes_de,
    para_formulario,
    para_mostrar,
)
from app.formulario_corte import DatosCorte, validar_corte
from app.horarios import cuando_recordar, programar_recordatorio
from app.logs import enmascarar
from app.rutas.errores import describir_error
from app.ulid import nuevo_ulid

plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "plantillas")
log = logging.getLogger(__name__)
ERRORES_DE_AWS = (BotoCoreError, ClientError)


class RutaAdmin(APIRoute):
    """Si AWS falla en una ruta de /admin, 503 con una página del panel (CA-02.12).

    Solo vale para este router: las páginas públicas tienen su propio 503 (CA-01.17) y el
    resto de la app no tiene manejador global. Los pasos que ya pasaron no se deshacen.
    """

    def get_route_handler(self):
        original = super().get_route_handler()

        async def manejar(request: Request) -> Response:
            try:
                return await original(request)
            except ERRORES_DE_AWS as error:
                ruta = request.url.path
                log.error(
                    "AWS no respondió en %s %s: %s", request.method, ruta, describir_error(error)
                )
                texto = "Tuvimos un problema con AWS. Revisa el panel antes de intentar de nuevo."
                return _mensaje(request, 503, "No pudimos completar la operación", texto)

        return manejar


# Primero la identidad (401) y luego el origen (403), antes de leer o cambiar nada. Las rutas
# que necesitan el correo declaran administrador otra vez: FastAPI lo calcula una sola vez.
router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(administrador), Depends(mismo_origen)],
    route_class=RutaAdmin,
)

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


def leer_formulario(
    barrios: Annotated[list[str], Form(default_factory=list)],
    servicio: Texto = "",
    inicio: Texto = "",
    fin: Texto = "",
    descripcion: Texto = "",
    fuente_url: Texto = "",
) -> dict:
    """Campos del formulario de corte tal como llegaron, para validarlos o mostrarlos otra vez."""
    return {
        "servicio": servicio,
        "barrios": barrios,
        "inicio": inicio,
        "fin": fin,
        "descripcion": descripcion,
        "fuente_url": fuente_url,
    }


Campos = Annotated[dict, Depends(leer_formulario)]
Admin = Annotated[str, Depends(administrador)]


def _con_datos(base: dict, datos: DatosCorte, horario: str | None) -> Corte:
    """Corte con los datos validados del formulario y el resto de base (CA-02.4, CA-02.9)."""
    return Corte(
        **base,
        servicio=datos.servicio,
        barrios=datos.barrios,
        inicio=datos.inicio,
        fin=datos.fin,
        descripcion=datos.descripcion,
        mes=mes_de(datos.inicio),
        fuente_url=datos.fuente_url,
        horario=horario,
    )


def _cuando(estado, datos: DatosCorte, ahora: datetime) -> datetime | None:
    return cuando_recordar(desde_texto_utc(datos.inicio), estado.settings.horas_recordatorio, ahora)


def _no_existe(request: Request) -> HTMLResponse:
    return _mensaje(request, 404, "El corte no existe", "Revisa el enlace o vuelve al panel.")


def _no_editable(request: Request, motivo: str) -> HTMLResponse:
    return _mensaje(request, 409, "No se puede editar el corte", motivo)


def _registrar_en_log(accion: str, corte: Corte, admin: str) -> None:
    """Una línea por registro, edición o cancelación, sin el correo completo (CA-02.14)."""
    log.info(
        "Corte %s %s: %s en %d barrio(s), por %s",
        corte.corte_id,
        accion,
        corte.servicio,
        len(corte.barrios),
        enmascarar(admin),
    )


@router.post("/cortes", response_class=HTMLResponse)
def registrar(request: Request, admin: Admin, campos: Campos):
    """Guarda el corte, programa el recordatorio y encola el aviso (CA-02.4, CA-02.5)."""
    estado = request.app.state
    ahora = estado.reloj()
    datos, errores = validar_corte(campos, estado.catalogo, ahora)
    if errores:
        return _formulario(request, 422, "Registrar un corte", "/admin/cortes", campos, errores)

    corte_id = nuevo_ulid(ahora)
    cuando = _cuando(estado, datos, ahora)
    base = {"corte_id": corte_id, "estado": PROGRAMADO, "creado_por": admin}
    corte = _con_datos(base, datos, nombre_horario(corte_id) if cuando else None)
    # Orden de CA-02.12: guardar, horario, cola.
    estado.cortes.crear(corte)
    if cuando:
        programar_recordatorio(estado.horarios, corte_id, cuando)
    encolar(estado.sqs, estado.settings.cola_avisos_url, mensaje_corte("aviso", corte_id))
    _registrar_en_log("registrado", corte, admin)
    return RedirectResponse("/admin", status_code=303)


@router.get("/cortes/{corte_id}", response_class=HTMLResponse)
def formulario_de_edicion(request: Request, corte_id: str) -> HTMLResponse:
    """Formulario lleno con los datos del corte, en hora de Colombia (CA-02.8, CA-02.10)."""
    estado = request.app.state
    corte = estado.cortes.obtener(corte_id)
    if corte is None:
        return _no_existe(request)
    if motivo := editable(corte, estado.reloj()):
        return _no_editable(request, motivo)
    valores = {
        "servicio": corte.servicio,
        "barrios": corte.barrios,
        "inicio": para_formulario(corte.inicio),
        "fin": para_formulario(corte.fin),
        "descripcion": corte.descripcion,
        "fuente_url": corte.fuente_url or "",
    }
    return _formulario(request, 200, "Editar corte", f"/admin/cortes/{corte_id}", valores, {})


@router.post("/cortes/{corte_id}", response_class=HTMLResponse)
def editar(request: Request, corte_id: str, admin: Admin, campos: Campos):
    """Actualiza el corte, reemplaza su horario y re-avisa si cambian barrios o fechas (CA-02.9)."""
    estado = request.app.state
    ahora = estado.reloj()
    anterior = estado.cortes.obtener(corte_id)
    if anterior is None:
        return _no_existe(request)
    if motivo := editable(anterior, ahora):
        return _no_editable(request, motivo)
    datos, errores = validar_corte(campos, estado.catalogo, ahora)
    if errores:
        accion = f"/admin/cortes/{corte_id}"
        return _formulario(request, 422, "Editar corte", accion, campos, errores)

    cuando = _cuando(estado, datos, ahora)
    base = {"corte_id": corte_id, "estado": anterior.estado, "creado_por": anterior.creado_por}
    corte = _con_datos(base, datos, nombre_horario(corte_id) if cuando else None)
    try:
        estado.cortes.reemplazar(corte)
    except CorteNoModificable:
        return _no_editable(request, "El corte cambió mientras lo editabas: ya no está programado.")
    estado.horarios.borrar(nombre_horario(corte_id))
    if cuando:
        programar_recordatorio(estado.horarios, corte_id, cuando)
    # Decisión 6: el aviso sale otra vez solo si cambian los barrios (como conjunto) o las fechas.
    cambio = (set(corte.barrios), corte.inicio, corte.fin) != (
        set(anterior.barrios),
        anterior.inicio,
        anterior.fin,
    )
    if cambio:
        encolar(estado.sqs, estado.settings.cola_avisos_url, mensaje_corte("aviso", corte_id))
    _registrar_en_log("editado", corte, admin)
    return RedirectResponse("/admin", status_code=303)


@router.post("/cortes/{corte_id}/cancelar", response_class=HTMLResponse)
def cancelar(request: Request, corte_id: str, admin: Admin):
    """Cancela el corte, borra su horario y encola la cancelacion (CA-02.11, CA-02.10)."""
    estado = request.app.state
    corte = estado.cortes.obtener(corte_id)
    if corte is None:
        return _no_existe(request)
    if motivo := cancelable(corte, estado.reloj()):
        return _mensaje(request, 409, "No se puede cancelar el corte", motivo)
    try:
        estado.cortes.cancelar(corte_id)
    except CorteNoModificable:
        motivo = "El corte cambió mientras lo cancelabas: ya no está programado."
        return _mensaje(request, 409, "No se puede cancelar el corte", motivo)
    # Orden de CA-02.12: guardar, horario, cola.
    estado.horarios.borrar(nombre_horario(corte_id))
    encolar(estado.sqs, estado.settings.cola_avisos_url, mensaje_corte("cancelacion", corte_id))
    _registrar_en_log("cancelado", corte, admin)
    return RedirectResponse("/admin", status_code=303)
