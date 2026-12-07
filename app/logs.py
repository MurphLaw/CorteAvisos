"""Logs de la app (F01, CA-01.15). El formato JSON llega con S4-04.

Ningún log lleva un correo completo ni un token: la carga de los tokens no va cifrada y
contiene el correo (specs/02-arquitectura.md, "Tokens").
"""

import logging
import re
import sys

_TOKEN = re.compile(r"(token=)[^&\s\"]+")


def enmascarar(correo: str) -> str:
    """ana@ejemplo.com → a***@ejemplo.com. Igual que en la Lambda, que no se puede importar."""
    usuario, arroba, dominio = correo.partition("@")
    if not arroba or not usuario:
        return "***"
    return f"{usuario[0]}***@{dominio}"


class FiltroTokens(logging.Filter):
    """Cambia token=<valor> por token=*** en el log de acceso de uvicorn.

    uvicorn.access registra la ruta con su query string como argumento posicional; el
    formateador de uvicorn desempaqueta esos argumentos, así que se conserva la tupla y solo
    se reemplaza el texto.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                _TOKEN.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args
            )
        if isinstance(record.msg, str):
            record.msg = _TOKEN.sub(r"\1***", record.msg)
        return True


def configurar_logs() -> None:
    """Log de app.* en INFO hacia stdout y filtro de tokens en el log de acceso de uvicorn.

    Uvicorn configura sus loggers antes de llamar a create_app(); sus filtros se conservan.
    """
    log = logging.getLogger("app")
    log.setLevel(logging.INFO)
    if not log.handlers:
        consola = logging.StreamHandler(sys.stdout)
        consola.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        log.addHandler(consola)

    acceso = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, FiltroTokens) for f in acceso.filters):
        acceso.addFilter(FiltroTokens())
