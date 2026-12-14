"""CA-03.4 y CA-03.6: lecturas de la Lambda en DynamoDB (corte, barrios y confirmados), sin Scan.

Los datos se escriben con los repositorios de la app, para comprobar que la Lambda lee el
mismo formato que la app escribe.
"""

from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws

from app.config import Settings
from app.cortes import Corte as CorteApp
from app.cortes import Cortes
from app.suscripciones import Suscripciones
from notificador.datos import Corte, confirmados, nombres_de_barrios, obtener_corte
from scripts.local.inicializar import inicializar

AHORA = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
TABLA_BARRIOS = "avisacorte-barrios"
TABLA_SUSCRIPCIONES = "avisacorte-suscripciones"
TABLA_CORTES = "avisacorte-cortes"
CATALOGO = (
    "barrio_id,codigo_oficial,nombre,comuna,tipo\n"
    "alameda,0901,Alameda,9,barrio\n"
    "el-ingenio,1709,El Ingenio,17,barrio\n"
    "san-fernando,1902,San Fernando,19,barrio\n"
)
CORTE_ID = "01JD0000000000000000000000"


@pytest.fixture
def dynamodb(tmp_path):
    with mock_aws():
        csv = tmp_path / "barrios.csv"
        csv.write_text(CATALOGO, encoding="utf-8")
        cliente = boto3.client("dynamodb", region_name="us-east-1")
        inicializar(cliente, Settings(), csv)
        yield cliente


class Espia:
    """Envuelve un cliente de DynamoDB y registra el nombre y los argumentos de cada llamada."""

    def __init__(self, cliente):
        self._cliente = cliente
        self.llamadas = []

    def __getattr__(self, nombre):
        metodo = getattr(self._cliente, nombre)

        def llamar(**kwargs):
            self.llamadas.append((nombre, kwargs))
            return metodo(**kwargs)

        return llamar

    def operaciones(self):
        return [nombre for nombre, _ in self.llamadas]


def corte_app(**cambios) -> CorteApp:
    datos = {
        "corte_id": CORTE_ID,
        "servicio": "agua",
        "barrios": ["san-fernando", "el-ingenio"],
        "inicio": "2026-12-14T13:00:00Z",
        "fin": "2026-12-14T19:00:00Z",
        "descripcion": "Mantenimiento.",
        "estado": "programado",
        "creado_por": "admin@avisacorte.local",
        "mes": "2026-12",
        "fuente_url": "https://www.emcali.com.co/anuncio",
        "horario": f"avisacorte-recordatorio-{CORTE_ID}",
    }
    return CorteApp(**(datos | cambios))


# --- Corte (CA-03.4) ---


def test_ca_03_4_lee_el_corte_que_escribe_la_app(dynamodb):
    """CA-03.4: la Lambda lee el corte por su corte_id, con los campos que usan los correos."""
    Cortes(dynamodb, TABLA_CORTES).crear(corte_app())
    espia = Espia(dynamodb)

    corte = obtener_corte(espia, TABLA_CORTES, CORTE_ID)

    assert corte == Corte(
        corte_id=CORTE_ID,
        servicio="agua",
        barrios=["san-fernando", "el-ingenio"],
        inicio="2026-12-14T13:00:00Z",
        fin="2026-12-14T19:00:00Z",
        descripcion="Mantenimiento.",
        estado="programado",
        fuente_url="https://www.emcali.com.co/anuncio",
    )
    # Lectura consistente: el mensaje llega justo después de que la app escribe.
    assert espia.llamadas[0][0] == "get_item"
    assert espia.llamadas[0][1]["ConsistentRead"] is True


def test_ca_03_4_corte_sin_fuente(dynamodb):
    Cortes(dynamodb, TABLA_CORTES).crear(corte_app(fuente_url=None, horario=None))

    assert obtener_corte(dynamodb, TABLA_CORTES, CORTE_ID).fuente_url is None


def test_ca_03_4_corte_cancelado(dynamodb):
    cortes = Cortes(dynamodb, TABLA_CORTES)
    cortes.crear(corte_app())
    cortes.cancelar(CORTE_ID)

    assert obtener_corte(dynamodb, TABLA_CORTES, CORTE_ID).estado == "cancelado"


def test_ca_03_4_corte_inexistente_es_none(dynamodb):
    assert obtener_corte(dynamodb, TABLA_CORTES, "01JDNOEXISTE0000000000000") is None


# --- Nombres de los barrios (CA-03.3, CA-03.9) ---


def test_nombres_en_el_orden_del_corte(dynamodb):
    """Los nombres salen del catálogo, en el orden de los barrios del corte."""
    nombres = nombres_de_barrios(dynamodb, TABLA_BARRIOS, ["san-fernando", "alameda", "el-ingenio"])
    assert nombres == ["San Fernando", "Alameda", "El Ingenio"]


def test_barrio_que_no_esta_en_el_catalogo_muestra_su_id(dynamodb):
    """Si un barrio_id ya no está en el catálogo, se muestra el barrio_id."""
    assert nombres_de_barrios(dynamodb, TABLA_BARRIOS, ["alameda", "ya-no-existe"]) == [
        "Alameda",
        "ya-no-existe",
    ]


def test_mas_de_100_barrios_se_leen_en_grupos_de_100(dynamodb):
    """BatchGetItem acepta hasta 100 claves: 150 barrios son 2 lecturas, sin Scan."""
    ids = [f"barrio-{i:03d}" for i in range(150)]
    for i, barrio_id in enumerate(ids):
        dynamodb.put_item(
            TableName=TABLA_BARRIOS,
            Item={"barrio_id": {"S": barrio_id}, "nombre": {"S": f"Barrio {i}"}},
        )
    espia = Espia(dynamodb)

    nombres = nombres_de_barrios(espia, TABLA_BARRIOS, ids)

    assert nombres == [f"Barrio {i}" for i in range(150)]
    assert espia.operaciones() == ["batch_get_item", "batch_get_item"]


class BatchConPendientes:
    """BatchGetItem que la primera vez deja una clave sin procesar, como hace AWS con throttling."""

    def __init__(self, cliente, veces_sin_procesar=1):
        self._cliente = cliente
        self.veces_sin_procesar = veces_sin_procesar
        self.llamadas = 0

    def batch_get_item(self, RequestItems):
        self.llamadas += 1
        ((tabla, pedido),) = RequestItems.items()
        if self.llamadas <= self.veces_sin_procesar:
            primera, *resto = pedido["Keys"]
            respuesta = (
                self._cliente.batch_get_item(RequestItems={tabla: pedido | {"Keys": resto}})
                if resto
                else {"Responses": {tabla: []}}
            )
            respuesta["UnprocessedKeys"] = {tabla: pedido | {"Keys": [primera]}}
            return respuesta
        return self._cliente.batch_get_item(RequestItems=RequestItems)


def test_reintenta_las_claves_sin_procesar(dynamodb):
    """Las claves que BatchGetItem deja en UnprocessedKeys se piden otra vez."""
    doble = BatchConPendientes(dynamodb)

    nombres = nombres_de_barrios(doble, TABLA_BARRIOS, ["san-fernando", "alameda"])

    assert nombres == ["San Fernando", "Alameda"]
    assert doble.llamadas == 2


def test_claves_sin_procesar_que_no_se_resuelven_dan_error(dynamodb):
    """Si las claves siguen sin procesar tras varios intentos, se lanza un error (el mensaje
    se reporta como fallido y SQS lo reintenta)."""
    doble = BatchConPendientes(dynamodb, veces_sin_procesar=100)

    with pytest.raises(RuntimeError):
        nombres_de_barrios(doble, TABLA_BARRIOS, ["san-fernando", "alameda"])


# --- Suscriptores confirmados (CA-03.4, CA-03.6) ---


def test_ca_03_4_confirmados_del_barrio_sin_scan(dynamodb):
    """CA-03.4: solo las suscripciones confirmada del barrio, con Query por barrio_id."""
    suscripciones = Suscripciones(dynamodb, TABLA_SUSCRIPCIONES)
    suscripciones.guardar_pendientes("ana@ejemplo.com", ["san-fernando", "alameda"], AHORA)
    suscripciones.guardar_pendientes("beto@ejemplo.com", ["san-fernando"], AHORA)
    suscripciones.guardar_pendientes("caro@ejemplo.com", ["san-fernando"], AHORA)
    suscripciones.confirmar("ana@ejemplo.com", ["san-fernando", "alameda"])
    suscripciones.confirmar("caro@ejemplo.com", ["san-fernando"])
    espia = Espia(dynamodb)

    correos = confirmados(espia, TABLA_SUSCRIPCIONES, "san-fernando")

    assert sorted(correos) == ["ana@ejemplo.com", "caro@ejemplo.com"]
    assert espia.operaciones() == ["query"]


def test_ca_03_6_barrio_sin_confirmados(dynamodb):
    """CA-03.6: un barrio sin suscriptores, o solo con pendientes, no da destinatarios."""
    Suscripciones(dynamodb, TABLA_SUSCRIPCIONES).guardar_pendientes(
        "ana@ejemplo.com", ["alameda"], AHORA
    )

    assert confirmados(dynamodb, TABLA_SUSCRIPCIONES, "alameda") == []
    assert confirmados(dynamodb, TABLA_SUSCRIPCIONES, "el-ingenio") == []


class QueryEnDosPaginas:
    """Query que devuelve los resultados en dos páginas, como DynamoDB pasado 1 MB."""

    def __init__(self):
        self.pedidos = []

    def query(self, **kwargs):
        self.pedidos.append(kwargs)
        if "ExclusiveStartKey" not in kwargs:
            return {
                "Items": [{"email": {"S": "ana@ejemplo.com"}}],
                "LastEvaluatedKey": {"barrio_id": {"S": "x"}, "email": {"S": "ana@ejemplo.com"}},
            }
        return {"Items": [{"email": {"S": "beto@ejemplo.com"}}]}


def test_ca_03_4_confirmados_pagina_hasta_el_final():
    """CA-03.4: la consulta sigue LastEvaluatedKey hasta la última página."""
    doble = QueryEnDosPaginas()

    correos = confirmados(doble, TABLA_SUSCRIPCIONES, "san-fernando")

    assert correos == ["ana@ejemplo.com", "beto@ejemplo.com"]
    assert len(doble.pedidos) == 2
    assert doble.pedidos[1]["ExclusiveStartKey"]["email"] == {"S": "ana@ejemplo.com"}
