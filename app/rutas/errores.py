"""Errores de AWS en las rutas (CA-01.6, CA-01.17)."""

from botocore.exceptions import ClientError


def describir_error(error: Exception) -> str:
    """Operación y código del error de AWS para el log, por ejemplo "PutItem: ResourceNotFound".

    No incluye el mensaje completo, que podría repetir datos de la petición (CA-01.15).
    """
    if isinstance(error, ClientError):
        codigo = error.response.get("Error", {}).get("Code", "ClientError")
        return f"{error.operation_name}: {codigo}"
    return type(error).__name__
