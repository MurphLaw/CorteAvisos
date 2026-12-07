import logging
import sys

import boto3
from fastapi import FastAPI

from app.aws import cliente_dynamodb
from app.catalogo import Catalogo
from app.clave import leer_clave
from app.config import Settings
from app.horarios import Horarios, HorariosLocal, HorariosScheduler, arn_de_cola
from app.rutas import salud


def configurar_logs() -> None:
    """Log de app.* en INFO hacia stdout. Uvicorn solo configura sus propios loggers.

    El formato JSON llega con S4-04.
    """
    log = logging.getLogger("app")
    log.setLevel(logging.INFO)
    if not log.handlers:
        consola = logging.StreamHandler(sys.stdout)
        consola.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        log.addHandler(consola)


def crear_horarios(settings: Settings) -> Horarios:
    if settings.app_env == "local":
        return HorariosLocal()
    return HorariosScheduler(
        boto3.client("scheduler", region_name=settings.aws_region),
        grupo=settings.scheduler_grupo,
        cola_arn=arn_de_cola(settings.cola_avisos_url, settings.aws_region),
        rol_arn=settings.scheduler_rol_arn,
    )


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
    app.include_router(salud.router)
    return app
