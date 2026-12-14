import pytest

from notificador import handler as modulo_handler

# Lo que reciben los manejadores falsos de las pruebas del handler. Las pruebas que necesitan
# dependencias reales las arman con desde_entorno o las fijan con monkeypatch.
DEPENDENCIAS_DE_PRUEBA = object()


@pytest.fixture(autouse=True)
def dependencias_fijas(monkeypatch):
    """El handler no arma Dependencias desde el entorno de la máquina que corre las pruebas."""
    monkeypatch.setattr(modulo_handler, "DEPENDENCIAS", DEPENDENCIAS_DE_PRUEBA)
    return DEPENDENCIAS_DE_PRUEBA
