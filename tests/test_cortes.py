"""Repositorio de cortes en avisacorte-cortes (F02-T02)."""

from dataclasses import replace
from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws

from app.config import Settings
from app.cortes import (
    CANCELADO,
    PROGRAMADO,
    Corte,
    CorteNoModificable,
    Cortes,
    cancelable,
    editable,
    nombre_horario,
)
from scripts.local.inicializar import crear_tablas

TABLA = "avisacorte-cortes"
CORTE_ID = "01JEXAMPLE0000000000000000"
AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


def corte(**cambios) -> Corte:
    valores = {
        "corte_id": CORTE_ID,
        "servicio": "agua",
        "barrios": ["el-ingenio", "san-fernando-viejo"],
        "inicio": "2026-12-10T13:00:00Z",
        "fin": "2026-12-10T23:00:00Z",
        "descripcion": "Mantenimiento de redes",
        "estado": PROGRAMADO,
        "creado_por": "admin@avisacorte.local",
        "mes": "2026-12",
    }
    return Corte(**(valores | cambios))


@pytest.fixture
def dynamodb():
    with mock_aws():
        cliente = boto3.client("dynamodb", region_name="us-east-1")
        crear_tablas(cliente, Settings())
        yield cliente


@pytest.fixture
def repo(dynamodb):
    return Cortes(dynamodb, TABLA)


# Crear y obtener


def test_ca_02_4_crea_y_obtiene_el_corte_con_todos_sus_campos(repo, dynamodb):
    """CA-02.4: se guardan servicio, barrios, fechas UTC, descripción, estado, autor y mes."""
    nuevo = corte(fuente_url="https://www.emcali.com.co/anuncio", horario=nombre_horario(CORTE_ID))
    repo.crear(nuevo)

    assert repo.obtener(CORTE_ID) == nuevo
    item = dynamodb.get_item(TableName=TABLA, Key={"corte_id": {"S": CORTE_ID}})["Item"]
    assert item["barrios"] == {"L": [{"S": "el-ingenio"}, {"S": "san-fernando-viejo"}]}
    assert item["inicio"] == {"S": "2026-12-10T13:00:00Z"}
    assert item["estado"] == {"S": PROGRAMADO}
    assert item["mes"] == {"S": "2026-12"}


def test_ca_02_4_fuente_url_y_horario_no_se_escriben_si_faltan(repo, dynamodb):
    """CA-02.4 y CA-02.5: sin fuente ni horario, el item no tiene esos atributos."""
    repo.crear(corte())

    item = dynamodb.get_item(TableName=TABLA, Key={"corte_id": {"S": CORTE_ID}})["Item"]
    assert "fuente_url" not in item
    assert "horario" not in item
    assert repo.obtener(CORTE_ID).fuente_url is None


def test_ca_02_4_crear_no_pisa_un_corte_existente(repo, dynamodb):
    """CA-02.4: un corte_id repetido no reemplaza al corte guardado."""
    repo.crear(corte())
    with pytest.raises(dynamodb.exceptions.ConditionalCheckFailedException):
        repo.crear(corte(descripcion="Otro"))
    assert repo.obtener(CORTE_ID).descripcion == "Mantenimiento de redes"


def test_ca_02_10_obtener_un_corte_inexistente_da_none(repo):
    """CA-02.10: la ruta responde 404 cuando el corte no existe."""
    assert repo.obtener("NOEXISTE") is None


class DynamoDBQueNoSeUsa:
    def __getattr__(self, nombre):
        raise AssertionError(f"No debía llamar a DynamoDB ({nombre})")


@pytest.mark.parametrize("corte_id", ["A" * 27, "x" * 3000, "01jexample", "../otra", "UNO DOS"])
def test_ca_02_10_un_corte_id_con_otra_forma_da_none_sin_leer_dynamodb(corte_id):
    """CA-02.10: un corte_id que no es de hasta 26 mayúsculas o dígitos (como un ULID) no existe.

    No se lee: DynamoDB rechaza claves de más de 2048 bytes con un error (sería 503, no 404).
    """
    assert Cortes(DynamoDBQueNoSeUsa(), TABLA).obtener(corte_id) is None


def test_ca_02_5_nombre_del_horario_de_recordatorio():
    """CA-02.5: avisacorte-recordatorio-<corte_id>, dentro de los 64 caracteres de Scheduler."""
    nombre = nombre_horario("01JEZ5Q2M3X4Y5Z6A7B8C9D0EF")
    assert nombre == "avisacorte-recordatorio-01JEZ5Q2M3X4Y5Z6A7B8C9D0EF"
    assert len(nombre) <= 64


# Reemplazar (editar) y cancelar


def test_ca_02_9_reemplazar_actualiza_el_corte_programado(repo):
    """CA-02.9: se guardan los datos nuevos y se quita el horario si ya no hay."""
    repo.crear(corte(horario=nombre_horario(CORTE_ID), fuente_url="https://a.example"))
    editado = corte(barrios=["alameda"], inicio="2027-01-05T13:00:00Z", mes="2027-01")

    repo.reemplazar(editado)

    assert repo.obtener(CORTE_ID) == editado


def test_ca_02_10_reemplazar_un_corte_cancelado_lanza_corte_no_modificable(repo):
    """CA-02.10: si el corte se canceló en medio, la edición no lo pisa."""
    repo.crear(corte())
    repo.cancelar(CORTE_ID)

    with pytest.raises(CorteNoModificable):
        repo.reemplazar(corte(descripcion="Editado"))
    assert repo.obtener(CORTE_ID).estado == CANCELADO
    assert repo.obtener(CORTE_ID).descripcion == "Mantenimiento de redes"


def test_ca_02_10_reemplazar_un_corte_inexistente_no_lo_crea(repo):
    """CA-02.10: reemplazar nunca crea un corte."""
    with pytest.raises(CorteNoModificable):
        repo.reemplazar(corte())
    assert repo.obtener(CORTE_ID) is None


def test_ca_02_11_cancelar_cambia_solo_el_estado(repo):
    """CA-02.11: el corte pasa a cancelado y conserva sus datos."""
    original = corte(horario=nombre_horario(CORTE_ID))
    repo.crear(original)

    repo.cancelar(CORTE_ID)

    assert repo.obtener(CORTE_ID) == replace(original, estado=CANCELADO)


def test_ca_02_10_cancelar_dos_veces_lanza_corte_no_modificable(repo):
    """CA-02.10: un corte cancelado no se vuelve a cancelar."""
    repo.crear(corte())
    repo.cancelar(CORTE_ID)
    with pytest.raises(CorteNoModificable):
        repo.cancelar(CORTE_ID)


def test_ca_02_10_cancelar_un_corte_inexistente_no_lo_crea(repo):
    """CA-02.10: cancelar nunca crea un corte."""
    with pytest.raises(CorteNoModificable):
        repo.cancelar(CORTE_ID)
    assert repo.obtener(CORTE_ID) is None


# Lista por el índice por-mes


def test_ca_02_3_de_los_meses_ordena_por_inicio_y_filtra_por_mes(repo):
    """CA-02.3: solo los meses pedidos, ordenados por inicio (también entre meses)."""
    repo.crear(corte(corte_id="C", inicio="2027-01-02T13:00:00Z", mes="2027-01"))
    repo.crear(corte(corte_id="A", inicio="2026-12-20T13:00:00Z", mes="2026-12"))
    repo.crear(corte(corte_id="B", inicio="2026-12-08T13:00:00Z", mes="2026-12"))
    repo.crear(corte(corte_id="X", inicio="2027-02-01T13:00:00Z", mes="2027-02"))
    repo.crear(corte(corte_id="Y", inicio="2026-11-30T13:00:00Z", mes="2026-11"))

    cortes = repo.de_los_meses(["2026-12", "2027-01"])

    assert [c.corte_id for c in cortes] == ["B", "A", "C"]


class ConsultaDeAUno:
    """Cliente que obliga a paginar: cada Query devuelve un solo item."""

    def __init__(self, real):
        self._real = real
        self.consultas = []

    def query(self, **parametros):
        self.consultas.append(parametros)
        return self._real.query(**parametros, Limit=1)

    def __getattr__(self, nombre):
        return getattr(self._real, nombre)


def test_ca_02_3_de_los_meses_lee_todas_las_paginas_del_indice(dynamodb):
    """CA-02.3: la lista usa el índice por-mes y sigue LastEvaluatedKey."""
    repo = Cortes(dynamodb, TABLA)
    for i in range(3):
        repo.crear(corte(corte_id=f"C{i}", inicio=f"2026-12-1{i}T13:00:00Z"))

    espia = ConsultaDeAUno(dynamodb)
    cortes = Cortes(espia, TABLA).de_los_meses(["2026-12"])

    assert [c.corte_id for c in cortes] == ["C0", "C1", "C2"]
    assert len(espia.consultas) >= 3
    assert all(c["IndexName"] == "por-mes" for c in espia.consultas)


def test_ca_02_3_de_los_meses_sin_cortes_da_lista_vacia(repo):
    """CA-02.3: un mes sin cortes no es un error."""
    assert repo.de_los_meses(["2026-12", "2027-01"]) == []


# Editable y cancelable


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({}, None),
        ({"estado": CANCELADO}, "El corte está cancelado."),
        ({"inicio": "2026-12-07T15:00:00Z"}, "El corte ya empezó."),
        ({"inicio": "2026-12-07T10:00:00Z"}, "El corte ya empezó."),
    ],
)
def test_ca_02_10_editable_si_esta_programado_y_no_ha_empezado(cambios, motivo):
    """CA-02.10: editable devuelve None o el motivo por el que no se puede editar."""
    assert editable(corte(**cambios), AHORA) == motivo


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({}, None),
        ({"inicio": "2026-12-07T10:00:00Z"}, None),
        ({"estado": CANCELADO}, "El corte está cancelado."),
        ({"fin": "2026-12-07T15:00:00Z"}, "El corte ya terminó."),
        ({"inicio": "2026-12-06T10:00:00Z", "fin": "2026-12-06T20:00:00Z"}, "El corte ya terminó."),
    ],
)
def test_ca_02_10_cancelable_si_esta_programado_y_no_ha_terminado(cambios, motivo):
    """CA-02.10: un corte que ya empezó se puede cancelar; uno que terminó, no."""
    assert cancelable(corte(**cambios), AHORA) == motivo
