from fastapi import FastAPI

from app.config import Settings
from app.rutas import salud


def create_app(settings: Settings | None = None) -> FastAPI:
    """Arma la app. Falla al arrancar si la configuración no es válida."""
    settings = settings or Settings()

    app = FastAPI(title="AvisaCorte")
    app.state.settings = settings
    app.include_router(salud.router)
    return app
