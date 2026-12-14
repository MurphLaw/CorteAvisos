import json
import logging

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.config import Settings
from app.main import create_app
from scripts.local.inicializar import inicializar

# Variables de specs/02-arquitectura.md que lee la app.
VARIABLES_APP = [
    "APP_ENV",
    "AWS_REGION",
    "TABLA_BARRIOS",
    "TABLA_SUSCRIPCIONES",
    "TABLA_CORTES",
    "COLA_AVISOS_URL",
    "SCHEDULER_GRUPO",
    "SCHEDULER_ROL_ARN",
    "PARAM_CLAVE_TOKENS",
    "URL_PUBLICA",
    "HORAS_RECORDATORIO",
    "DYNAMODB_ENDPOINT",
    "SQS_ENDPOINT",
    # Solo la Lambda.
    "REMITENTE",
    "CORREOS_POR_SEGUNDO",
]


@pytest.fixture(autouse=True)
def credenciales_aws_falsas(monkeypatch):
    """Ninguna prueba puede llegar a la cuenta real de AWS."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)


@pytest.fixture(autouse=True)
def log_de_la_app_limpio():
    """create_app() agrega un handler al logger "app"; cada prueba empieza y termina sin él."""
    log = logging.getLogger("app")
    log.handlers.clear()
    log.setLevel(logging.NOTSET)
    yield
    log.handlers.clear()
    log.setLevel(logging.NOTSET)


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch):
    """Las pruebas no dependen de las variables de la máquina que las corre."""
    for nombre in VARIABLES_APP:
        monkeypatch.delenv(nombre, raising=False)


# Configuración de prod con valores de ejemplo (sin cuenta real) y el parámetro de la clave.
PARAM_CLAVE = "/avisacorte/clave-tokens"
CLAVE_PROD = "clave-de-prueba-para-prod"


def settings_prod(**cambios):
    valores = {
        "app_env": "prod",
        "cola_avisos_url": "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos",
        "scheduler_rol_arn": "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler",
        "param_clave_tokens": PARAM_CLAVE,
        "url_publica": "https://cortes.tu-dominio.com",
    }
    return Settings(**(valores | cambios))


@pytest.fixture
def ssm_con_clave():
    """SSM simulado con el parámetro SecureString de la clave de tokens (CA-I03.3)."""
    with mock_aws():
        ssm = boto3.client("ssm", region_name="us-east-1")
        ssm.put_parameter(Name=PARAM_CLAVE, Value=CLAVE_PROD, Type="SecureString")
        yield ssm


# App en prod contra moto, para las pruebas de rutas de F01.
ANA = "ana@ejemplo.com"
TABLA_SUSCRIPCIONES = "avisacorte-suscripciones"
CATALOGO = (
    "barrio_id,codigo_oficial,nombre,comuna,tipo\n"
    "alameda,0901,Alameda,9,barrio\n"
    "el-ingenio,1709,El Ingenio,17,barrio\n"
    "san-fernando-viejo,1910,San Fernando Viejo,19,barrio\n"
    "granada,0201,Granada,2,barrio\n"
    "versalles,0202,Versalles,2,barrio\n"
    "el-lido,1901,El Lido,19,barrio\n"
)


class Entorno:
    def __init__(self, dynamodb, sqs, cola_url, app):
        self.dynamodb, self.sqs, self.cola_url, self.app = dynamodb, sqs, cola_url, app
        self.cliente = TestClient(app)

    def suscripciones(self) -> dict[tuple[str, str], dict[str, str]]:
        items = self.dynamodb.scan(TableName=TABLA_SUSCRIPCIONES)["Items"]
        return {
            (i["barrio_id"]["S"], i["email"]["S"]): {
                "estado": i["estado"]["S"],
                "creado_en": i["creado_en"]["S"],
            }
            for i in items
        }

    def mensajes(self) -> list[dict]:
        recibidos = []
        while True:
            lote = self.sqs.receive_message(QueueUrl=self.cola_url, MaxNumberOfMessages=10)
            if not lote.get("Messages"):
                return recibidos
            recibidos += [json.loads(m["Body"]) for m in lote["Messages"]]


@pytest.fixture
def entorno(ssm_con_clave, tmp_path):
    """App en prod contra moto: tablas, catálogo de 6 barrios, cola y clave en SSM."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(CATALOGO, encoding="utf-8")
    dynamodb = boto3.client("dynamodb", region_name="us-east-1")
    inicializar(dynamodb, Settings(), csv)
    sqs = boto3.client("sqs", region_name="us-east-1")
    cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
    app = create_app(settings_prod(cola_avisos_url=cola_url))
    return Entorno(dynamodb, sqs, cola_url, app)


# App en local contra moto, para las pruebas de /admin de F02: administrador simulado y
# horarios en el log. Los endpoints estándar de AWS hacen que moto atienda las llamadas.
DYNAMODB_MOTO = "https://dynamodb.us-east-1.amazonaws.com"
SQS_MOTO = "https://sqs.us-east-1.amazonaws.com"


@pytest.fixture
def entorno_local(tmp_path):
    """App en local contra moto: tablas, catálogo de 6 barrios y cola."""
    with mock_aws():
        csv = tmp_path / "barrios.csv"
        csv.write_text(CATALOGO, encoding="utf-8")
        dynamodb = boto3.client("dynamodb", region_name="us-east-1")
        inicializar(dynamodb, Settings(), csv)
        sqs = boto3.client("sqs", region_name="us-east-1")
        cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
        settings = Settings(
            app_env="local",
            dynamodb_endpoint=DYNAMODB_MOTO,
            sqs_endpoint=SQS_MOTO,
            cola_avisos_url=cola_url,
        )
        yield Entorno(dynamodb, sqs, cola_url, create_app(settings))
