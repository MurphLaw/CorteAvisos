import boto3
from fastapi import FastAPI

from app.config import Settings
from app.horarios import Horarios, HorariosLocal, HorariosScheduler, arn_de_cola
from app.rutas import salud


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

    app = FastAPI(title="AvisaCorte")
    app.state.settings = settings
    app.state.horarios = crear_horarios(settings)
    app.include_router(salud.router)
    return app
