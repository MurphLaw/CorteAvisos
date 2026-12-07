"""Clave que firma los tokens de confirmación y baja (F01, CA-01.12).

En prod vive en SSM Parameter Store como SecureString (CA-I03.3) y se lee una sola vez al
arrancar. En local no hay SSM: se usa una constante de desarrollo.
"""

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings

# No es un secreto: solo vale con APP_ENV=local y no firma nada en prod.
CLAVE_LOCAL = b"avisacorte-clave-local-de-desarrollo-no-secreta"


class ErrorClave(RuntimeError):
    """No se pudo leer la clave de SSM; la app no debe arrancar sin ella."""


def leer_clave(settings: Settings, ssm=None) -> bytes:
    """La clave es el valor del parámetro como texto UTF-8, igual que en la Lambda."""
    if settings.app_env == "local":
        return CLAVE_LOCAL
    nombre = settings.param_clave_tokens
    ssm = ssm or boto3.client("ssm", region_name=settings.aws_region)
    try:
        respuesta = ssm.get_parameter(Name=nombre, WithDecryption=True)
    except (BotoCoreError, ClientError) as error:
        raise ErrorClave(f"No se pudo leer el parámetro de SSM {nombre}: {error}") from error
    return respuesta["Parameter"]["Value"].encode("utf-8")
