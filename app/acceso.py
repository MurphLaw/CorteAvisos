"""Acceso a /admin (F02): identidad que pone el ALB y comprobación de Origin.

El login lo hace el ALB con Cognito (invariante 6). La app lee el correo de la carga del JWT
de x-amzn-oidc-data sin verificar la firma (decisión 5 de F02): confía en que solo el ALB
llega a la tarea (invariante 5) y en que toda ruta /admin pasa por la regla /admin*.
"""

import base64
import binascii
import json
from urllib.parse import urlsplit

from fastapi import Request

ENCABEZADO_ALB = "x-amzn-oidc-data"
# Administrador simulado en local (CA-02.1): un correo fijo que no es de nadie.
ADMIN_LOCAL = "admin@avisacorte.local"
METODOS_SIN_CAMBIOS = ("GET", "HEAD")


class NoAutorizado(Exception):
    """Petición a /admin sin identidad del ALB (401)."""


class OrigenNoPermitido(Exception):
    """POST a /admin desde otro origen (403)."""


def correo_del_encabezado(valor: str | None) -> str | None:
    """email de la carga del JWT del ALB, o None si el encabezado no se puede leer."""
    partes = (valor or "").split(".")
    if len(partes) != 3:
        return None
    carga = partes[1]
    try:
        datos = json.loads(base64.urlsafe_b64decode(carga + "=" * (-len(carga) % 4)))
    except (binascii.Error, ValueError):  # UnicodeDecodeError y JSONDecodeError son ValueError.
        return None
    correo = datos.get("email") if isinstance(datos, dict) else None
    return correo if isinstance(correo, str) and correo else None


def administrador(request: Request) -> str:
    """Correo del administrador: el simulado en local, el del ALB en prod (CA-02.1, CA-02.2)."""
    if request.app.state.settings.app_env == "local":
        return ADMIN_LOCAL
    correo = correo_del_encabezado(request.headers.get(ENCABEZADO_ALB))
    if correo is None:
        raise NoAutorizado
    return correo


def _origen(url: str) -> str:
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}".lower()


def mismo_origen(request: Request) -> None:
    """Un POST con Origin distinto del de URL_PUBLICA no sigue (CA-02.13). Sin Origin, sigue."""
    if request.method in METODOS_SIN_CAMBIOS:
        return
    origen = request.headers.get("origin")
    if origen is not None and _origen(origen) != _origen(request.app.state.settings.url_publica):
        raise OrigenNoPermitido
