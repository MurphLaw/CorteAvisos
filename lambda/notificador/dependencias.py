"""Configuración de la Lambda, leída una vez por contenedor (F03, CA-03.12, CA-03.14, CA-03.15).

Solo variables de entorno (specs/02-arquitectura.md). En prod la clave de tokens se lee de
SSM; en local se usa la misma clave fija de desarrollo que la app (app/clave.py).
"""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from notificador.correo import Correo, Ritmo, correo_desde_entorno

# No es un secreto: solo vale con APP_ENV=local. Debe ser igual a la de app/clave.py.
CLAVE_LOCAL = b"avisacorte-clave-local-de-desarrollo-no-secreta"
URL_PUBLICA_LOCAL = "http://localhost:8080"


class ErrorConfiguracion(RuntimeError):
    """Falta o es inválida una variable de entorno, o no se pudo leer la clave de SSM."""


@dataclass
class Dependencias:
    dynamodb: object
    sqs: object
    cola_url: str
    tabla_barrios: str
    tabla_suscripciones: str
    tabla_cortes: str
    clave: bytes
    correo: Correo
    url_publica: str
    ritmo: Ritmo
    reloj: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))


def _obligatoria(entorno: Mapping[str, str], nombre: str) -> str:
    valor = entorno.get(nombre)
    if not valor:
        raise ErrorConfiguracion(f"Falta la variable de entorno {nombre}")
    return valor


def _correos_por_segundo(entorno: Mapping[str, str]) -> float:
    texto = entorno.get("CORREOS_POR_SEGUNDO", "1")
    try:
        valor = float(texto)
    except ValueError:
        valor = math.nan
    if not math.isfinite(valor) or valor <= 0:
        raise ErrorConfiguracion(
            f"CORREOS_POR_SEGUNDO debe ser un número mayor que 0, no {texto!r}"
        )
    return valor


def _clave_de_ssm(nombre: str, ssm) -> bytes:
    try:
        respuesta = ssm.get_parameter(Name=nombre, WithDecryption=True)
    except (BotoCoreError, ClientError) as error:
        raise ErrorConfiguracion(
            f"No se pudo leer el parámetro de SSM {nombre}: {type(error).__name__}"
        ) from error
    # El valor tal cual, como texto UTF-8, sin decodificar el base64 (contrato de tokens).
    return respuesta["Parameter"]["Value"].encode("utf-8")


def desde_entorno(entorno: Mapping[str, str], ssm=None) -> Dependencias:
    local = entorno.get("APP_ENV", "prod") == "local"
    region = entorno.get("AWS_REGION", "us-east-1")
    ritmo = Ritmo(_correos_por_segundo(entorno))
    cola_url = _obligatoria(entorno, "COLA_AVISOS_URL")

    if local:
        url_publica = entorno.get("URL_PUBLICA") or URL_PUBLICA_LOCAL
        clave = CLAVE_LOCAL
    else:
        url_publica = _obligatoria(entorno, "URL_PUBLICA")
        nombre_clave = _obligatoria(entorno, "PARAM_CLAVE_TOKENS")
        _obligatoria(entorno, "REMITENTE")
        clave = _clave_de_ssm(nombre_clave, ssm or boto3.client("ssm", region_name=region))

    def cliente(servicio: str, variable_endpoint: str):
        endpoint = entorno.get(variable_endpoint) if local else None
        return boto3.client(servicio, region_name=region, endpoint_url=endpoint)

    return Dependencias(
        dynamodb=cliente("dynamodb", "DYNAMODB_ENDPOINT"),
        sqs=cliente("sqs", "SQS_ENDPOINT"),
        cola_url=cola_url,
        tabla_barrios=entorno.get("TABLA_BARRIOS", "avisacorte-barrios"),
        tabla_suscripciones=entorno.get("TABLA_SUSCRIPCIONES", "avisacorte-suscripciones"),
        tabla_cortes=entorno.get("TABLA_CORTES", "avisacorte-cortes"),
        clave=clave,
        correo=correo_desde_entorno(entorno),
        url_publica=url_publica,
        ritmo=ritmo,
    )
