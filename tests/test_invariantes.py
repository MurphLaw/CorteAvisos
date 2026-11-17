import ast
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "app"
NOTIFICADOR = RAIZ / "lambda" / "notificador"
SERVICIOS_DE_CORREO = {"ses", "sesv2"}
# La Lambda se despliega sin dependencias empaquetadas: el runtime trae boto3 y botocore.
PERMITIDOS_EN_LAMBDA = set(sys.stdlib_module_names) | {"boto3", "botocore", "notificador"}


def modulos_importados(codigo: str) -> list[tuple[str, int]]:
    """Paquete de primer nivel de cada import absoluto, con su línea."""
    importados = []
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, ast.Import):
            importados += [(a.name.split(".")[0], nodo.lineno) for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            importados.append((nodo.module.split(".")[0], nodo.lineno))
    return importados


def violaciones_de_imports(carpeta: Path, permitido) -> list[str]:
    return [
        f"{archivo.relative_to(RAIZ)}:{linea} importa {modulo}"
        for archivo in sorted(carpeta.rglob("*.py"))
        for modulo, linea in modulos_importados(archivo.read_text(encoding="utf-8"))
        if not permitido(modulo)
    ]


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


def test_ca_00_8_app_no_importa_el_notificador():
    """CA-00.8: app/ no importa el paquete notificador, que es el que tiene CorreoSES."""
    violaciones = violaciones_de_imports(APP, lambda modulo: modulo != "notificador")

    assert not violaciones, f"app/ no puede usar el código de la Lambda: {violaciones}"


@pytest.mark.parametrize(
    ("codigo", "esperado"),
    [
        ("import pydantic", ["pydantic"]),
        ("from fastapi import FastAPI", ["fastapi"]),
        ("import json, boto3\nfrom notificador.correo import Correo", []),
        ("from botocore.exceptions import ClientError\nfrom . import handler", []),
    ],
)
def test_ca_00_17_detector_de_imports(codigo, esperado):
    """CA-00.17: el detector distingue imports permitidos y prohibidos en la Lambda."""
    prohibidos = [m for m, _ in modulos_importados(codigo) if m not in PERMITIDOS_EN_LAMBDA]

    assert prohibidos == esperado


def test_ca_00_17_la_lambda_solo_importa_stdlib_y_boto3():
    """CA-00.17: lambda/notificador/ solo importa la biblioteca estándar, boto3 y notificador."""
    violaciones = violaciones_de_imports(NOTIFICADOR, lambda m: m in PERMITIDOS_EN_LAMBDA)

    assert not violaciones, f"La Lambda no empaqueta dependencias: {violaciones}"
