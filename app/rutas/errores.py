"""Errores de AWS en las rutas (CA-01.6, CA-01.17)."""

from botocore.exceptions import ClientError


def codigo_de_error(error: Exception) -> str:
    """Solo el código del error de AWS: el mensaje completo podría repetir datos (CA-01.15)."""
    if isinstance(error, ClientError):
        return error.response.get("Error", {}).get("Code", "ClientError")
    return type(error).__name__
