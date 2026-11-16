"""Configuración de la app, leída solo de variables de entorno (specs/02-arquitectura.md)."""

from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings

# Valores para docker compose y pruebas; ElasticMQ usa siempre la cuenta 000000000000.
DYNAMODB_ENDPOINT_LOCAL = "http://localhost:8000"
SQS_ENDPOINT_LOCAL = "http://localhost:9324"
COLA_AVISOS_URL_LOCAL = f"{SQS_ENDPOINT_LOCAL}/000000000000/avisacorte-avisos"
PARAM_CLAVE_TOKENS_LOCAL = "/avisacorte/clave-tokens"
URL_PUBLICA_LOCAL = "http://localhost:8080"

OBLIGATORIAS_EN_PROD = ("cola_avisos_url", "scheduler_rol_arn", "param_clave_tokens", "url_publica")


class Settings(BaseSettings):
    app_env: Literal["local", "prod"] = "local"
    aws_region: str = "us-east-1"
    tabla_barrios: str = "avisacorte-barrios"
    tabla_suscripciones: str = "avisacorte-suscripciones"
    tabla_cortes: str = "avisacorte-cortes"
    cola_avisos_url: str | None = None
    scheduler_grupo: str = "avisacorte"
    scheduler_rol_arn: str | None = None
    param_clave_tokens: str | None = None
    url_publica: str | None = None
    horas_recordatorio: int = 12
    dynamodb_endpoint: str | None = None
    sqs_endpoint: str | None = None

    @model_validator(mode="after")
    def completar_segun_entorno(self) -> "Settings":
        if self.app_env == "prod":
            faltan = [n.upper() for n in OBLIGATORIAS_EN_PROD if not getattr(self, n)]
            if faltan:
                raise ValueError(f"Faltan variables obligatorias en prod: {', '.join(faltan)}")
            return self

        self.dynamodb_endpoint = self.dynamodb_endpoint or DYNAMODB_ENDPOINT_LOCAL
        self.sqs_endpoint = self.sqs_endpoint or SQS_ENDPOINT_LOCAL
        self.cola_avisos_url = self.cola_avisos_url or COLA_AVISOS_URL_LOCAL
        self.param_clave_tokens = self.param_clave_tokens or PARAM_CLAVE_TOKENS_LOCAL
        self.url_publica = self.url_publica or URL_PUBLICA_LOCAL
        return self
