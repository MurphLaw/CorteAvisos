"""Repositorio de suscripciones y cola de avisos (F01-T05)."""

import json
from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws

from app.cola import encolar, mensaje_confirmacion, mensaje_corte
from app.config import Settings
from app.suscripciones import (
    CONFIRMADA,
    PENDIENTE,
    Suscripciones,
    email_valido,
    normalizar,
)
from scripts.local.inicializar import crear_tablas

AHORA = datetime(2026, 12, 6, 15, 30, 0, tzinfo=UTC)
DESPUES = datetime(2026, 12, 7, 9, 0, 0, tzinfo=UTC)
ANA = "ana@ejemplo.com"
LUIS = "luis@ejemplo.com"
TABLA = "avisacorte-suscripciones"


@pytest.fixture
def dynamodb():
    with mock_aws():
        cliente = boto3.client("dynamodb", region_name="us-east-1")
        crear_tablas(cliente, Settings())
        yield cliente


@pytest.fixture
def repo(dynamodb):
    return Suscripciones(dynamodb, TABLA)


def tabla(dynamodb) -> dict[tuple[str, str], dict[str, str]]:
    """(barrio_id, email) → {estado, creado_en}."""
    items = dynamodb.scan(TableName=TABLA)["Items"]
    return {
        (i["barrio_id"]["S"], i["email"]["S"]): {
            "estado": i["estado"]["S"],
            "creado_en": i["creado_en"]["S"],
        }
        for i in items
    }


# Correo: normalización y formato


def test_ca_01_4_normaliza_espacios_y_mayusculas():
    """CA-01.4: el correo se guarda sin espacios alrededor y en minúsculas."""
    assert normalizar("  Ana@Ejemplo.COM \t") == ANA


@pytest.mark.parametrize(
    "email",
    ["ana@ejemplo.com", "a.b+avisos@sub.ejemplo.co", "x@x.example", "a" * 242 + "@ejemplo.com"],
)
def test_ca_01_2_correos_validos(email):
    """CA-01.2 (apoyo): local@dominio.tld y como máximo 254 caracteres (el último tiene 254)."""
    assert email_valido(email)


@pytest.mark.parametrize(
    "email",
    [
        "",
        "ana",
        "ana@",
        "@ejemplo.com",
        "ana@ejemplo",
        "ana @ejemplo.com",
        "ana@@ejemplo.com",
        "ana@ejemplo..com",
        "ana@.com",
        "ana@ejemplo.com.",
        "a" * 243 + "@ejemplo.com",
    ],
)
def test_ca_01_2_correos_invalidos(email):
    """CA-01.2 (apoyo): sin formato local@dominio.tld o con más de 254 caracteres (el último)."""
    assert not email_valido(email)


# Guardar


def test_ca_01_1_guarda_una_suscripcion_pendiente_por_barrio(repo, dynamodb):
    """CA-01.1 (apoyo): un par barrio–correo pendiente por barrio, con creado_en en UTC."""
    repo.guardar_pendientes(ANA, ["el-ingenio", "san-fernando-viejo"], AHORA)

    assert tabla(dynamodb) == {
        ("el-ingenio", ANA): {"estado": PENDIENTE, "creado_en": "2026-12-06T15:30:00Z"},
        ("san-fernando-viejo", ANA): {"estado": PENDIENTE, "creado_en": "2026-12-06T15:30:00Z"},
    }


def test_ca_01_5_no_toca_una_suscripcion_confirmada(repo, dynamodb):
    """CA-01.5: volver a suscribirse no duplica ni regresa a pendiente una confirmada."""
    repo.guardar_pendientes(ANA, ["el-ingenio"], AHORA)
    repo.confirmar(ANA, ["el-ingenio"])

    repo.guardar_pendientes(ANA, ["el-ingenio", "san-fernando-viejo"], DESPUES)

    assert tabla(dynamodb) == {
        ("el-ingenio", ANA): {"estado": CONFIRMADA, "creado_en": "2026-12-06T15:30:00Z"},
        ("san-fernando-viejo", ANA): {"estado": PENDIENTE, "creado_en": "2026-12-07T09:00:00Z"},
    }


def test_ca_01_5_una_pendiente_sigue_pendiente(repo, dynamodb):
    """CA-01.5: una suscripción pendiente se mantiene pendiente y no se duplica."""
    repo.guardar_pendientes(ANA, ["el-ingenio"], AHORA)
    repo.guardar_pendientes(ANA, ["el-ingenio"], DESPUES)

    assert tabla(dynamodb) == {
        ("el-ingenio", ANA): {"estado": PENDIENTE, "creado_en": "2026-12-07T09:00:00Z"},
    }


# Confirmar


def test_ca_01_7_confirma_solo_los_barrios_pedidos(repo, dynamodb):
    """CA-01.7: pasan a confirmada las suscripciones del correo en esos barrios; las demás no."""
    repo.guardar_pendientes(ANA, ["el-ingenio", "san-fernando-viejo"], AHORA)
    repo.guardar_pendientes(LUIS, ["el-ingenio"], AHORA)

    confirmados = repo.confirmar(ANA, ["el-ingenio"])

    assert confirmados == ["el-ingenio"]
    estados = {clave: v["estado"] for clave, v in tabla(dynamodb).items()}
    assert estados == {
        ("el-ingenio", ANA): CONFIRMADA,
        ("san-fernando-viejo", ANA): PENDIENTE,
        ("el-ingenio", LUIS): PENDIENTE,
    }


def test_ca_01_7_confirmar_dos_veces_da_el_mismo_resultado(repo, dynamodb):
    """CA-01.7: abrir el enlace otra vez confirma lo mismo."""
    repo.guardar_pendientes(ANA, ["el-ingenio"], AHORA)

    assert repo.confirmar(ANA, ["el-ingenio"]) == ["el-ingenio"]
    assert repo.confirmar(ANA, ["el-ingenio"]) == ["el-ingenio"]
    assert tabla(dynamodb)[("el-ingenio", ANA)]["estado"] == CONFIRMADA


def test_ca_01_8_confirmar_no_crea_suscripciones(repo, dynamodb):
    """CA-01.8: si la suscripción ya no existe (baja), confirmar no la crea."""
    assert repo.confirmar(ANA, ["el-ingenio"]) == []
    assert tabla(dynamodb) == {}


def test_ca_01_8_confirma_las_que_existen_e_ignora_las_demas(repo, dynamodb):
    """CA-01.8: con algunas existentes, confirma esas y no crea las otras."""
    repo.guardar_pendientes(ANA, ["san-fernando-viejo"], AHORA)

    confirmados = repo.confirmar(ANA, ["el-ingenio", "san-fernando-viejo"])

    assert confirmados == ["san-fernando-viejo"]
    assert set(tabla(dynamodb)) == {("san-fernando-viejo", ANA)}


# Baja


def test_ca_01_9_borra_todas_las_suscripciones_del_correo(repo, dynamodb):
    """CA-01.9: se eliminan todas las del correo, en todos los barrios y en cualquier estado."""
    repo.guardar_pendientes(
        ANA, ["el-ingenio", "san-fernando-viejo", "sector-altos-de-menga"], AHORA
    )
    repo.confirmar(ANA, ["el-ingenio"])
    repo.guardar_pendientes(LUIS, ["el-ingenio"], AHORA)

    borradas = repo.dar_de_baja(ANA)

    assert borradas == 3
    assert set(tabla(dynamodb)) == {("el-ingenio", LUIS)}


def test_ca_01_9_baja_repetida_o_sin_suscripciones_no_falla(repo, dynamodb):
    """CA-01.9: darse de baja otra vez, o sin suscripciones, no falla ni borra nada más."""
    repo.guardar_pendientes(ANA, ["el-ingenio"], AHORA)

    assert repo.dar_de_baja(ANA) == 1
    assert repo.dar_de_baja(ANA) == 0
    assert repo.dar_de_baja(LUIS) == 0


class IndicePaginado:
    """Cliente falso: el índice por-email devuelve dos páginas."""

    def __init__(self):
        self.consultas, self.borrados = [], []

    def query(self, **parametros):
        self.consultas.append(parametros)
        if "ExclusiveStartKey" not in parametros:
            return {
                "Items": [{"barrio_id": {"S": "el-ingenio"}}],
                "LastEvaluatedKey": {"email": {"S": ANA}, "barrio_id": {"S": "el-ingenio"}},
            }
        return {"Items": [{"barrio_id": {"S": "san-fernando-viejo"}}]}

    def delete_item(self, **parametros):
        self.borrados.append(parametros["Key"]["barrio_id"]["S"])


def test_ca_01_9_la_baja_recorre_todas_las_paginas_del_indice():
    """CA-01.9: con muchas suscripciones, la consulta por-email sigue todas las páginas."""
    cliente = IndicePaginado()

    assert Suscripciones(cliente, TABLA).dar_de_baja(ANA) == 2
    assert cliente.borrados == ["el-ingenio", "san-fernando-viejo"]
    assert cliente.consultas[0]["IndexName"] == "por-email"


# Cola


def test_ca_01_1_mensaje_confirmacion_sigue_el_contrato():
    """CA-01.1 (apoyo): el mensaje confirmacion de specs/02-arquitectura.md."""
    assert mensaje_confirmacion(ANA, ["el-ingenio"]) == {
        "version": 1,
        "tipo": "confirmacion",
        "email": ANA,
        "barrios": ["el-ingenio"],
    }


def test_ca_01_1_encolar_envia_el_mensaje_como_json():
    """CA-01.1 (apoyo): encolar() deja el mensaje en la cola como JSON."""
    with mock_aws():
        sqs = boto3.client("sqs", region_name="us-east-1")
        url = sqs.create_queue(QueueName="avisacorte-avisos")["QueueUrl"]

        encolar(sqs, url, mensaje_confirmacion(ANA, ["el-ingenio"]))

        mensajes = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10)["Messages"]
        assert [json.loads(m["Body"]) for m in mensajes] == [
            mensaje_confirmacion(ANA, ["el-ingenio"])
        ]


@pytest.mark.parametrize("tipo", ["aviso", "recordatorio", "cancelacion"])
def test_ca_02_4_mensajes_de_corte_siguen_el_contrato(tipo):
    """CA-02.4, CA-02.5 y CA-02.11: {"version": 1, "tipo": …, "corte_id": …}."""
    assert mensaje_corte(tipo, "01JDPRUEBA") == {
        "version": 1,
        "tipo": tipo,
        "corte_id": "01JDPRUEBA",
    }


def test_ca_02_4_mensaje_de_corte_con_tipo_desconocido_es_un_error():
    """CA-02.4: solo aviso, recordatorio y cancelacion (specs/02-arquitectura.md)."""
    with pytest.raises(ValueError):
        mensaje_corte("correo", "01JDPRUEBA")
