import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
SERVICIOS_DE_CORREO = {"ses", "sesv2"}


def usos_de_ses(codigo: str) -> list[int]:
    """Líneas donde se crea un cliente o recurso de boto3 para SES."""
    lineas = []
    for nodo in ast.walk(ast.parse(codigo)):
        if not isinstance(nodo, ast.Call):
            continue
        funcion = nodo.func
        nombre = funcion.attr if isinstance(funcion, ast.Attribute) else getattr(funcion, "id", "")
        if nombre not in {"client", "resource"}:
            continue
        por_nombre = [k.value for k in nodo.keywords if k.arg == "service_name"]
        argumentos = list(nodo.args[:1]) + por_nombre
        if any(isinstance(a, ast.Constant) and a.value in SERVICIOS_DE_CORREO for a in argumentos):
            lineas.append(nodo.lineno)
    return lineas


@pytest.mark.parametrize(
    "codigo",
    [
        'import boto3\nboto3.client("ses")',
        'import boto3\nboto3.client("sesv2", region_name="us-east-1")',
        'import boto3\nboto3.client(service_name="ses")',
        'import boto3\nboto3.session.Session().client("ses")',
        'from boto3 import client\nclient("ses")',
    ],
)
def test_ca_00_8_detector_encuentra_clientes_de_ses(codigo):
    """CA-00.8: el detector reconoce las formas de crear un cliente de SES."""
    assert usos_de_ses(codigo)


def test_ca_00_8_detector_ignora_otros_servicios():
    """CA-00.8: el detector no confunde otros clientes de boto3 con SES."""
    assert not usos_de_ses('import boto3\nboto3.client("sqs")\nboto3.client("scheduler")')


def test_ca_00_8_app_no_crea_cliente_ses():
    """CA-00.8 e invariante 3: ningún módulo de app/ crea un cliente de SES."""
    violaciones = [
        f"{archivo.relative_to(APP.parent)}:{linea}"
        for archivo in sorted(APP.rglob("*.py"))
        for linea in usos_de_ses(archivo.read_text(encoding="utf-8"))
    ]

    assert not violaciones, f"Solo lambda/notificador/ puede usar SES: {violaciones}"
