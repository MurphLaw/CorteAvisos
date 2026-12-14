"""CA-03.2 y CA-03.4 a CA-03.8, CA-03.16: fan-out de `aviso`, `recordatorio` y `cancelacion`.

Cortes y suscripciones se escriben con los repositorios de la app, como en producción.
"""

import json
import logging

import pytest
from apoyo import AHORA, fallidos, registro
from botocore.exceptions import ClientError

from app.cortes import Corte, Cortes
from app.suscripciones import Suscripciones
from notificador.handler import handler

CORTE_ID = "01JD0000000000000000000000"
BARRIOS = ["san-fernando", "el-ingenio", "alameda"]


def guardar_corte(deps, estado="programado", barrios=BARRIOS):
    cortes = Cortes(deps.dynamodb, deps.tabla_cortes)
    cortes.crear(
        Corte(
            corte_id=CORTE_ID,
            servicio="agua",
            barrios=barrios,
            inicio="2026-12-14T13:00:00Z",
            fin="2026-12-14T19:00:00Z",
            descripcion="Mantenimiento.",
            estado="programado",
            creado_por="admin@avisacorte.local",
            mes="2026-12",
        )
    )
    if estado == "cancelado":
        cortes.cancelar(CORTE_ID)


def suscribir(deps, email, barrios, confirmar=True):
    suscripciones = Suscripciones(deps.dynamodb, deps.tabla_suscripciones)
    suscripciones.guardar_pendientes(email, barrios, AHORA)
    if confirmar:
        suscripciones.confirmar(email, barrios)


def mensajes_en_cola(deps) -> list[dict]:
    recibidos = []
    while True:
        lote = deps.sqs.receive_message(
            QueueUrl=deps.cola_url, MaxNumberOfMessages=10, VisibilityTimeout=300
        ).get("Messages", [])
        if not lote:
            return recibidos
        recibidos += [json.loads(m["Body"]) for m in lote]


def evento(tipo, message_id="m1", **campos) -> dict:
    cuerpo = {"version": 1, "tipo": tipo, "corte_id": CORTE_ID} | campos
    return {"Records": [registro(message_id, cuerpo)]}


class Espia:
    """Envuelve un cliente de boto3; registra las llamadas y permite reemplazar una operación."""

    def __init__(self, cliente, **reemplazos):
        self._cliente = cliente
        self._reemplazos = reemplazos
        self.llamadas = []

    def __getattr__(self, nombre):
        original = getattr(self._cliente, nombre)
        reemplazo = self._reemplazos.get(nombre)

        def llamar(**kwargs):
            self.llamadas.append((nombre, kwargs))
            return reemplazo(original, **kwargs) if reemplazo else original(**kwargs)

        return llamar

    def de(self, nombre):
        return [kwargs for n, kwargs in self.llamadas if n == nombre]


@pytest.fixture
def suscriptores(deps):
    """22 destinatarios únicos para el corte de BARRIOS, y otros que no deben recibir nada."""
    confirmados = [f"vecino{i:02d}@ejemplo.com" for i in range(21)]
    for email in confirmados:
        suscribir(deps, email, ["san-fernando"])
    # Sigue dos barrios del corte: recibe un solo correo.
    suscribir(deps, "ana@ejemplo.com", ["san-fernando", "el-ingenio"])
    # Pendientes y barrios fuera del corte: no reciben nada.
    suscribir(deps, "pendiente@ejemplo.com", ["alameda"], confirmar=False)
    suscribir(deps, "beto@ejemplo.com", ["tejares"])
    return sorted(confirmados + ["ana@ejemplo.com"])


# --- Fan-out (CA-03.4) ---


@pytest.mark.parametrize(
    ("tipo", "estado"),
    [("aviso", "programado"), ("recordatorio", "programado"), ("cancelacion", "cancelado")],
)
def test_ca_03_4_un_correo_por_destinatario_sin_repetidos(lambda_con, suscriptores, tipo, estado):
    """CA-03.4: un mensaje `correo` por suscriptor confirmado de los barrios del corte, sin
    repetidos, con la plantilla del tipo recibido."""
    guardar_corte(lambda_con, estado=estado)

    respuesta = handler(evento(tipo), None)

    assert fallidos(respuesta) == []
    encolados = mensajes_en_cola(lambda_con)
    assert sorted(m["email"] for m in encolados) == suscriptores
    assert all(
        m
        == {
            "version": 1,
            "tipo": "correo",
            "plantilla": tipo,
            "corte_id": CORTE_ID,
            "email": m["email"],
        }
        for m in encolados
    )


def test_ca_03_4_encola_en_lotes_de_10(lambda_con, suscriptores):
    """CA-03.4: 22 destinatarios son 3 llamadas a SendMessageBatch (10, 10 y 2)."""
    guardar_corte(lambda_con)
    espia = Espia(lambda_con.sqs)
    lambda_con.sqs = espia

    handler(evento("aviso"), None)

    tamanos = [len(kwargs["Entries"]) for kwargs in espia.de("send_message_batch")]
    assert tamanos == [10, 10, 2]


def test_ca_03_4_consulta_por_barrio_sin_scan(lambda_con, suscriptores):
    """CA-03.4: una consulta (Query) por cada barrio del corte; nunca Scan."""
    guardar_corte(lambda_con)
    espia = Espia(lambda_con.dynamodb)
    lambda_con.dynamodb = espia

    handler(evento("aviso"), None)

    operaciones = [nombre for nombre, _ in espia.llamadas]
    assert "scan" not in operaciones
    consultados = [k["ExpressionAttributeValues"][":barrio"]["S"] for k in espia.de("query")]
    assert consultados == BARRIOS


# --- Cortes cancelados (CA-03.5) ---


@pytest.mark.parametrize(
    ("tipo", "estado"),
    [("aviso", "cancelado"), ("recordatorio", "cancelado"), ("cancelacion", "programado")],
)
def test_ca_03_5_estado_que_no_corresponde_no_encola_nada(
    lambda_con, suscriptores, caplog, tipo, estado
):
    """CA-03.5: aviso o recordatorio de un corte cancelado, o cancelación de uno programado:
    no se encola ningún correo y una línea lo explica."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con, estado=estado)

    respuesta = handler(evento(tipo), None)

    assert fallidos(respuesta) == []
    assert mensajes_en_cola(lambda_con) == []
    assert CORTE_ID in caplog.text
    assert estado in caplog.text


# --- Sin suscriptores (CA-03.6) ---


def test_ca_03_6_sin_confirmados_no_encola_nada(lambda_con):
    """CA-03.6: barrios sin suscriptores o solo con pendientes: nada en la cola, sin error."""
    guardar_corte(lambda_con)
    suscribir(lambda_con, "pendiente@ejemplo.com", ["alameda"], confirmar=False)

    respuesta = handler(evento("aviso"), None)

    assert fallidos(respuesta) == []
    assert mensajes_en_cola(lambda_con) == []


# --- Corte inexistente (CA-03.7) ---


def test_ca_03_7_corte_inexistente_falla_y_se_registra(lambda_con, caplog):
    """CA-03.7: un corte_id que no está en la tabla: error en el log y mensaje fallido."""
    caplog.set_level(logging.INFO)

    respuesta = handler(evento("aviso"), None)

    assert fallidos(respuesta) == ["m1"]
    assert CORTE_ID in caplog.text
    assert mensajes_en_cola(lambda_con) == []


# --- Fallos a mitad del fan-out (CA-03.8) ---


def test_ca_03_8_entrada_rechazada_falla_y_no_retira_lo_encolado(lambda_con, suscriptores):
    """CA-03.8: si SendMessageBatch rechaza una entrada, el mensaje se reporta como fallido; los
    correo ya encolados se quedan en la cola."""
    guardar_corte(lambda_con)
    lotes = []

    def segundo_lote_con_un_rechazo(original, **kwargs):
        lotes.append(kwargs)
        if len(lotes) != 2:
            return original(**kwargs)
        primera, *resto = kwargs["Entries"]
        respuesta = original(**(kwargs | {"Entries": resto}))
        respuesta["Failed"] = [{"Id": primera["Id"], "SenderFault": False, "Code": "InternalError"}]
        return respuesta

    lambda_con.sqs = Espia(lambda_con.sqs, send_message_batch=segundo_lote_con_un_rechazo)

    respuesta = handler(evento("aviso"), None)

    assert fallidos(respuesta) == ["m1"]
    assert len(mensajes_en_cola(lambda_con)) == 19


def test_ca_03_8_fallo_de_dynamodb_falla(lambda_con, suscriptores, caplog):
    """CA-03.8: si falla la lectura de DynamoDB, el mensaje se reporta como fallido."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con)

    def falla(_original, **_kwargs):
        raise ClientError(
            {"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "lento"}},
            "Query",
        )

    lambda_con.dynamodb = Espia(lambda_con.dynamodb, query=falla)

    respuesta = handler(evento("aviso"), None)

    assert fallidos(respuesta) == ["m1"]
    assert "Query" in caplog.text
    assert mensajes_en_cola(lambda_con) == []


# --- Campos del contrato (CA-03.2) ---


@pytest.mark.parametrize("corte_id", [None, "", 123])
@pytest.mark.parametrize("tipo", ["aviso", "recordatorio", "cancelacion"])
def test_ca_03_2_sin_corte_id_falla(lambda_con, caplog, tipo, corte_id):
    """CA-03.2: un aviso, recordatorio o cancelación sin `corte_id` válido falla con el motivo."""
    caplog.set_level(logging.INFO)
    cuerpo = {"version": 1, "tipo": tipo}
    if corte_id is not None:
        cuerpo["corte_id"] = corte_id

    respuesta = handler({"Records": [registro("m1", cuerpo)]}, None)

    assert fallidos(respuesta) == ["m1"]
    assert "corte_id" in caplog.text


# --- Logs (CA-03.16) ---


def test_ca_03_16_una_linea_por_fan_out_sin_correos(lambda_con, suscriptores, caplog):
    """CA-03.16: una línea por fan-out con corte_id, tipo y número de destinatarios; sin
    correos en el log."""
    caplog.set_level(logging.INFO)
    guardar_corte(lambda_con)

    handler(evento("recordatorio"), None)

    assert f"Fan-out de recordatorio del corte {CORTE_ID}: 22 destinatarios" in caplog.text
    assert "@ejemplo.com" not in caplog.text
