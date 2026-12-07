"""Catálogo de barrios en memoria (F01, CA-01.14; apoya CA-01.2 y CA-01.13)."""

import threading
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from app.catalogo import Catalogo
from app.config import Settings
from app.main import create_app
from scripts.local.inicializar import inicializar

MUESTRA = Path(__file__).parent / "datos" / "barrios_muestra.csv"
ENCABEZADO = "barrio_id,codigo_oficial,nombre,comuna,tipo"
CERRADO = "http://127.0.0.1:1"


class Espia:
    """Envuelve un cliente de DynamoDB y cuenta las llamadas a scan."""

    def __init__(self, cliente):
        self.cliente = cliente
        self.scans = 0

    def scan(self, **parametros):
        self.scans += 1
        return self.cliente.scan(**parametros)


@pytest.fixture
def dynamodb():
    with mock_aws():
        yield boto3.client("dynamodb", region_name="us-east-1")


def catalogo_desde(dynamodb, csv: Path) -> tuple[Catalogo, Espia]:
    inicializar(dynamodb, Settings(), csv)
    espia = Espia(dynamodb)
    return Catalogo(espia, Settings().tabla_barrios), espia


def test_ca_01_14_lee_la_tabla_una_sola_vez(dynamodb):
    """CA-01.14: tras la primera lectura, las consultas se responden desde memoria."""
    catalogo, espia = catalogo_desde(dynamodb, MUESTRA)

    for _ in range(5):
        assert catalogo.faltantes(["el-ingenio", "no-existe"]) == ["no-existe"]
        catalogo.por_comuna()
        catalogo.nombres(["el-ingenio"])

    assert espia.scans == 1


def test_ca_01_14_peticiones_concurrentes_leen_una_sola_vez(dynamodb):
    """CA-01.14: las rutas corren en un pool de hilos; la primera carga no se repite."""
    catalogo, espia = catalogo_desde(dynamodb, MUESTRA)
    hilos = [threading.Thread(target=catalogo.por_comuna) for _ in range(20)]

    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert espia.scans == 1


def test_ca_01_14_no_lee_la_tabla_al_crearse():
    """CA-01.14: create_app() arma el catálogo sin leerlo (con DynamoDB inalcanzable arranca)."""
    app = create_app(Settings(dynamodb_endpoint=CERRADO, sqs_endpoint=CERRADO))

    assert isinstance(app.state.catalogo, Catalogo)


class PaginasFalsas:
    """Cliente falso que devuelve el catálogo en dos páginas, como DynamoDB con más de 1 MB."""

    def __init__(self):
        self.llamadas = []

    def scan(self, **parametros):
        self.llamadas.append(parametros)
        if "ExclusiveStartKey" not in parametros:
            return {
                "Items": [item("el-ingenio", "El Ingenio", "17")],
                "LastEvaluatedKey": {"barrio_id": {"S": "el-ingenio"}},
            }
        return {"Items": [item("san-fernando-viejo", "San Fernando Viejo", "19")]}


def item(barrio_id, nombre, comuna):
    return {
        "barrio_id": {"S": barrio_id},
        "codigo_oficial": {"S": "0000"},
        "nombre": {"S": nombre},
        "comuna": {"S": comuna},
        "tipo": {"S": "barrio"},
    }


def test_ca_01_14_lee_todas_las_paginas():
    """CA-01.14: la única lectura recorre todas las páginas del Scan."""
    cliente = PaginasFalsas()
    catalogo = Catalogo(cliente, "avisacorte-barrios")

    assert catalogo.faltantes(["el-ingenio", "san-fernando-viejo"]) == []
    assert cliente.llamadas[1]["ExclusiveStartKey"] == {"barrio_id": {"S": "el-ingenio"}}
    assert len(cliente.llamadas) == 2


def test_ca_01_14_si_la_lectura_falla_se_reintenta_en_la_siguiente(dynamodb):
    """CA-01.14: un error de DynamoDB no deja el catálogo vacío en memoria."""
    catalogo = Catalogo(dynamodb, "avisacorte-barrios")
    with pytest.raises(ClientError):
        catalogo.por_comuna()

    inicializar(dynamodb, Settings(), MUESTRA)

    assert catalogo.faltantes(["el-ingenio"]) == []


def test_ca_01_14_una_tabla_vacia_no_queda_en_memoria(dynamodb, tmp_path):
    """CA-01.14: si la tabla está vacía (catálogo aún sin cargar), se vuelve a leer después."""
    vacio = tmp_path / "vacio.csv"
    vacio.write_text(f"{ENCABEZADO}\n", encoding="utf-8")
    catalogo, espia = catalogo_desde(dynamodb, vacio)
    assert catalogo.por_comuna() == []

    inicializar(dynamodb, Settings(), MUESTRA)

    assert catalogo.faltantes(["el-ingenio"]) == []
    assert espia.scans == 2


def test_ca_01_2_faltantes_conserva_el_orden_de_la_peticion(dynamodb):
    """CA-01.2 (apoyo): faltantes() dice qué barrio_id no está en el catálogo."""
    catalogo, _ = catalogo_desde(dynamodb, MUESTRA)

    assert catalogo.faltantes(["zz", "el-ingenio", "aa"]) == ["zz", "aa"]


def test_ca_01_13_por_comuna_ordena_comunas_numericamente_y_nombres_sin_tildes(dynamodb, tmp_path):
    """CA-01.13 (apoyo): comunas en orden numérico (2 antes que 10) y barrios por nombre sin
    distinguir tildes ni mayúsculas."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(
        f"{ENCABEZADO}\n"
        "alfonso-lopez,1001,Alfonso López,10,barrio\n"
        "alamos,1002,Álamos,10,barrio\n"
        "alameda,1003,alameda,10,barrio\n"
        "el-ingenio,0201,El Ingenio,2,barrio\n",
        encoding="utf-8",
    )
    catalogo, _ = catalogo_desde(dynamodb, csv)

    comunas = [(comuna, [b.nombre for b in barrios]) for comuna, barrios in catalogo.por_comuna()]

    assert comunas == [
        ("2", ["El Ingenio"]),
        ("10", ["alameda", "Álamos", "Alfonso López"]),
    ]


def test_ca_01_7_nombres_devuelve_los_nombres_en_el_orden_pedido(dynamodb):
    """CA-01.7 (apoyo): la página de confirmación nombra los barrios del token."""
    catalogo, _ = catalogo_desde(dynamodb, MUESTRA)

    assert catalogo.nombres(["san-fernando-viejo", "el-ingenio"]) == [
        "San Fernando Viejo",
        "El Ingenio",
    ]
