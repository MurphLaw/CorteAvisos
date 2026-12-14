import boto3
import pytest
from apoyo import AHORA, CATALOGO, CLAVE, URL_PUBLICA, CorreoQueGuarda, RitmoQueCuenta
from moto import mock_aws

from app.config import Settings
from notificador import handler as modulo_handler
from notificador.dependencias import Dependencias
from scripts.local.inicializar import inicializar

# Lo que reciben los manejadores falsos de las pruebas del handler. Las pruebas que necesitan
# dependencias reales usan la fixture `deps` o las arman con desde_entorno.
DEPENDENCIAS_DE_PRUEBA = object()


@pytest.fixture(autouse=True)
def dependencias_fijas(monkeypatch):
    """El handler no arma Dependencias desde el entorno de la máquina que corre las pruebas."""
    monkeypatch.setattr(modulo_handler, "DEPENDENCIAS", DEPENDENCIAS_DE_PRUEBA)
    return DEPENDENCIAS_DE_PRUEBA


@pytest.fixture
def deps(tmp_path):
    """Dependencias con DynamoDB y SQS de moto (tablas, catálogo y cola), reloj fijo, correo
    que guarda los envíos y ritmo que cuenta los turnos."""
    with mock_aws():
        csv = tmp_path / "barrios.csv"
        csv.write_text(CATALOGO, encoding="utf-8")
        dynamodb = boto3.client("dynamodb", region_name="us-east-1")
        inicializar(dynamodb, Settings(), csv)
        sqs = boto3.client("sqs", region_name="us-east-1")
        cola_url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]
        yield Dependencias(
            dynamodb=dynamodb,
            sqs=sqs,
            cola_url=cola_url,
            tabla_barrios="avisacorte-barrios",
            tabla_suscripciones="avisacorte-suscripciones",
            tabla_cortes="avisacorte-cortes",
            clave=CLAVE,
            correo=CorreoQueGuarda(),
            url_publica=URL_PUBLICA,
            ritmo=RitmoQueCuenta(),
            reloj=lambda: AHORA,
        )


@pytest.fixture
def lambda_con(deps, monkeypatch):
    """La Lambda con las Dependencias de moto, como si ya hubiera arrancado."""
    monkeypatch.setattr(modulo_handler, "DEPENDENCIAS", deps)
    return deps
