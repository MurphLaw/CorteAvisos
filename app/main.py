from datetime import UTC, datetime

import boto3
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.acceso import NoAutorizado, OrigenNoPermitido
from app.aws import cliente_dynamodb, cliente_sqs
from app.catalogo import Catalogo
from app.clave import leer_clave
from app.config import Settings
from app.cortes import Cortes
from app.horarios import Horarios, HorariosLocal, HorariosScheduler, arn_de_cola
from app.logs import configurar_logs
from app.rutas import admin, paginas, salud, suscripciones
from app.suscripciones import Suscripciones


def crear_horarios(settings: Settings) -> Horarios:
    if settings.app_env == "local":
        return HorariosLocal()
    return HorariosScheduler(
        boto3.client("scheduler", region_name=settings.aws_region),
        grupo=settings.scheduler_grupo,
        cola_arn=arn_de_cola(settings.cola_avisos_url, settings.aws_region),
        rol_arn=settings.scheduler_rol_arn,
    )


def motivo_de_validacion(error: RequestValidationError) -> str:
    """Motivo en español del primer error de FastAPI/Pydantic (CA-01.2)."""
    primero = error.errors()[0]
    ubicacion = primero.get("loc", ())
    if primero.get("type") == "json_invalid" or tuple(ubicacion) == ("body",):
        return "La petición debe ser JSON con los campos email y barrios."
    campo = next((str(p) for p in ubicacion[1:] if isinstance(p, str)), "")
    if primero.get("type") == "missing":
        return f"Falta el campo {campo}."
    return f"El campo {campo} no es válido."


async def datos_invalidos(request: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"mensaje": motivo_de_validacion(error)})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Arma la app. Falla al arrancar si la configuración no es válida."""
    settings = settings or Settings()
    configurar_logs()

    # Sin /docs, /redoc ni /openapi.json: no están en el contrato de rutas (CA-00.16).
    app = FastAPI(title="AvisaCorte", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.horarios = crear_horarios(settings)
    app.state.clave = leer_clave(settings)
    app.state.dynamodb = cliente_dynamodb(settings)
    # Se lee la primera vez que se usa, no al arrancar (CA-01.14).
    app.state.catalogo = Catalogo(app.state.dynamodb, settings.tabla_barrios)
    app.state.suscripciones = Suscripciones(app.state.dynamodb, settings.tabla_suscripciones)
    app.state.sqs = cliente_sqs(settings)
    app.state.cortes = Cortes(app.state.dynamodb, settings.tabla_cortes)
    # Las pruebas lo cambian para fijar la hora (editable, cancelable, recordatorios).
    app.state.reloj = lambda: datetime.now(UTC)
    app.add_exception_handler(RequestValidationError, datos_invalidos)
    app.add_exception_handler(NoAutorizado, admin.no_autorizado)
    app.add_exception_handler(OrigenNoPermitido, admin.origen_no_permitido)
    app.include_router(salud.router)
    app.include_router(suscripciones.router)
    app.include_router(paginas.router)
    app.include_router(admin.router)
    return app
