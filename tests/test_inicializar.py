from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.config import Settings
from scripts.local.inicializar import (
    ErrorCatalogo,
    crear_tablas,
    inicializar,
    leer_barrios,
    main,
)

MUESTRA = Path(__file__).parent / "datos" / "barrios_muestra.csv"


@pytest.fixture
def dynamodb():
    with mock_aws():
        yield boto3.client("dynamodb", region_name="us-east-1")


def claves(esquema):
    return {k["AttributeName"]: k["KeyType"] for k in esquema}


def test_ca_00_9_crea_tablas_e_indices_on_demand(dynamodb):
    """CA-00.9: crea las tres tablas con claves, índices y facturación on-demand."""
    crear_tablas(dynamodb, Settings())

    barrios = dynamodb.describe_table(TableName="avisacorte-barrios")["Table"]
    assert claves(barrios["KeySchema"]) == {"barrio_id": "HASH"}

    suscripciones = dynamodb.describe_table(TableName="avisacorte-suscripciones")["Table"]
    assert claves(suscripciones["KeySchema"]) == {"barrio_id": "HASH", "email": "RANGE"}
    (por_email,) = suscripciones["GlobalSecondaryIndexes"]
    assert por_email["IndexName"] == "por-email"
    assert claves(por_email["KeySchema"]) == {"email": "HASH", "barrio_id": "RANGE"}

    cortes = dynamodb.describe_table(TableName="avisacorte-cortes")["Table"]
    assert claves(cortes["KeySchema"]) == {"corte_id": "HASH"}
    (por_mes,) = cortes["GlobalSecondaryIndexes"]
    assert por_mes["IndexName"] == "por-mes"
    assert claves(por_mes["KeySchema"]) == {"mes": "HASH", "inicio": "RANGE"}

    for tabla in (barrios, suscripciones, cortes):
        assert tabla["BillingModeSummary"]["BillingMode"] == "PAY_PER_REQUEST"


def test_ca_00_9_crear_tablas_dos_veces_no_falla(dynamodb):
    """CA-00.9: si las tablas ya existen, el script no falla."""
    crear_tablas(dynamodb, Settings())
    crear_tablas(dynamodb, Settings())

    assert len(dynamodb.list_tables()["TableNames"]) == 3


def test_ca_00_11_script_con_csv_invalido_termina_con_error(tmp_path):
    """CA-00.11: con un CSV inválido, el script termina con código distinto de 0 y nombra la fila.

    La validación ocurre antes de conectarse a DynamoDB, así que no hace falta simularlo.
    """
    csv = tmp_path / "barrios.csv"
    csv.write_text(f"{ENCABEZADO}\nel-ingenio,170,El Ingenio,17,barrio\n", encoding="utf-8")

    with pytest.raises(SystemExit) as salida:
        main([str(csv)])

    # sys.exit con un texto termina con código 1 y escribe el texto en stderr.
    assert isinstance(salida.value.code, str)
    assert "Fila 2" in salida.value.code


def test_ca_00_9_script_se_niega_a_correr_fuera_de_local(monkeypatch):
    """CA-00.9: el script es solo para el entorno local; en AWS las tablas se crean en S2-04."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("COLA_AVISOS_URL", "https://sqs.us-east-1.amazonaws.com/123456789012/x")
    monkeypatch.setenv("SCHEDULER_ROL_ARN", "arn:aws:iam::123456789012:role/avisacorte/x")
    monkeypatch.setenv("PARAM_CLAVE_TOKENS", "/avisacorte/clave-tokens")
    monkeypatch.setenv("URL_PUBLICA", "https://cortes.tu-dominio.com")

    with pytest.raises(SystemExit, match="local"):
        main([str(MUESTRA)])


ENCABEZADO = "barrio_id,codigo_oficial,nombre,comuna,tipo"
CATALOGO_REAL = Path(__file__).resolve().parent.parent / "datos" / "barrios.csv"


def barrios_en_tabla(dynamodb):
    items = dynamodb.scan(TableName="avisacorte-barrios")["Items"]
    return {
        i["barrio_id"]["S"]: (
            i["codigo_oficial"]["S"],
            i["nombre"]["S"],
            i["comuna"]["S"],
            i["tipo"]["S"],
        )
        for i in items
    }


def test_ca_00_10_carga_barrios_y_es_repetible(dynamodb):
    """CA-00.10: cada fila queda en avisacorte-barrios con sus cinco campos; repetir no duplica."""
    esperado = {
        "san-fernando-viejo": ("1910", "San Fernando Viejo", "19", "barrio"),
        "el-ingenio": ("1709", "El Ingenio", "17", "barrio"),
        "sector-altos-de-menga": ("0223", "Sector Altos de Menga", "2", "sector"),
    }

    inicializar(dynamodb, Settings(), MUESTRA)
    assert barrios_en_tabla(dynamodb) == esperado

    inicializar(dynamodb, Settings(), MUESTRA)
    assert barrios_en_tabla(dynamodb) == esperado


def test_ca_00_10_el_catalogo_del_repositorio_es_valido():
    """CA-00.10: datos/barrios.csv cumple el formato (vigila el resultado de generar_barrios.py)."""
    barrios = leer_barrios(CATALOGO_REAL)

    assert len(barrios) > 300
    assert {b["comuna"] for b in barrios} == {str(n) for n in range(1, 23)}


def test_ca_01_16_el_catalogo_del_repositorio_sigue_siendo_valido():
    """CA-01.16: con la validación de nombre y comuna, datos/barrios.csv sigue pasando."""
    barrios = leer_barrios(CATALOGO_REAL)

    assert len(barrios) == 342
    assert all(b["nombre"] and b["comuna"] for b in barrios)


@pytest.mark.parametrize(
    ("filas", "fila"),
    [
        (
            "el-ingenio,1709,El Ingenio,17,barrio\nel-ingenio,1710,Otro,17,barrio",
            3,
        ),
        ("el-ingenio,1709,El Ingenio,17,barrio\n,1710,Sin id,17,barrio", 3),
        ("San Fernando,1910,San Fernando,19,barrio", 2),
        ("san-fernando-ñ,1910,San Fernando,19,barrio", 2),
        ("el-ingenio,170,El Ingenio,17,barrio", 2),
        ("el-ingenio,17A9,El Ingenio,17,barrio", 2),
        ("el-ingenio,1709,El Ingenio,17,vereda", 2),
    ],
    ids=[
        "repetido",
        "vacio",
        "no-slug-mayusculas",
        "no-slug-enie",
        "codigo-corto",
        "codigo-no-numerico",
        "tipo-desconocido",
    ],
)
def test_ca_00_11_csv_invalido_no_carga_nada(dynamodb, tmp_path, filas, fila):
    """CA-00.11: una fila inválida hace fallar el script, que indica la fila y no carga nada."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(f"{ENCABEZADO}\n{filas}\n", encoding="utf-8")
    crear_tablas(dynamodb, Settings())

    with pytest.raises(ErrorCatalogo, match=f"[Ff]ila {fila}"):
        inicializar(dynamodb, Settings(), csv)

    assert barrios_en_tabla(dynamodb) == {}


@pytest.mark.parametrize(
    ("fila_invalida", "campo"),
    [
        ("el-ingenio,1709,,17,barrio", "nombre"),
        ("el-ingenio,1709,   ,17,barrio", "nombre"),
        ("el-ingenio,1709,El Ingenio,,barrio", "comuna"),
        ("el-ingenio,1709,El Ingenio, ,barrio", "comuna"),
    ],
    ids=["nombre-vacio", "nombre-espacios", "comuna-vacia", "comuna-espacios"],
)
def test_ca_01_16_nombre_o_comuna_vacios_no_cargan_nada(dynamodb, tmp_path, fila_invalida, campo):
    """CA-01.16: una fila con nombre o comuna vacíos hace fallar la carga, que indica la fila
    y el campo, y no carga ningún barrio (tampoco los válidos de antes)."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(
        f"{ENCABEZADO}\nsan-fernando-viejo,1910,San Fernando Viejo,19,barrio\n{fila_invalida}\n",
        encoding="utf-8",
    )
    crear_tablas(dynamodb, Settings())

    with pytest.raises(ErrorCatalogo, match=f"Fila 3: {campo} vacío"):
        inicializar(dynamodb, Settings(), csv)

    assert barrios_en_tabla(dynamodb) == {}


@pytest.mark.parametrize(
    "encabezado",
    ["id,nombre", "barrio_id,nombre,comuna", "barrio_id,nombre,codigo_oficial,comuna,tipo"],
)
def test_ca_00_11_csv_con_otro_encabezado_falla(dynamodb, tmp_path, encabezado):
    """CA-00.11: el encabezado debe ser exactamente barrio_id,codigo_oficial,nombre,comuna,tipo."""
    csv = tmp_path / "barrios.csv"
    csv.write_text(f"{encabezado}\n", encoding="utf-8")

    with pytest.raises(ErrorCatalogo, match=ENCABEZADO):
        inicializar(dynamodb, Settings(), csv)
