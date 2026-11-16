import json
import logging

from notificador import handler as modulo
from notificador.handler import handler


def registro(message_id: str, cuerpo) -> dict:
    """Un registro con el formato del evento SQS → Lambda."""
    body = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)
    return {"messageId": message_id, "body": body, "eventSource": "aws:sqs"}


def fallidos(respuesta: dict) -> list[str]:
    return [f["itemIdentifier"] for f in respuesta["batchItemFailures"]]


def test_ca_00_13_lote_vacio_responde_sin_fallidos():
    """CA-00.13: un lote vacío responde con el formato de respuesta parcial y nada fallido."""
    assert handler({"Records": []}, None) == {"batchItemFailures": []}


def test_ca_00_13_tipo_sin_manejador_se_registra_y_falla(caplog):
    """CA-00.13: un mensaje cuyo tipo no tiene manejador se registra y se reporta como fallido."""
    caplog.set_level(logging.INFO)
    evento = {"Records": [registro("m1", {"version": 1, "tipo": "aviso", "corte_id": "01JD"})]}

    respuesta = handler(evento, None)

    assert fallidos(respuesta) == ["m1"]
    assert "aviso" in caplog.text


def test_ca_00_13_solo_fallan_los_mensajes_con_problemas(monkeypatch):
    """CA-00.13: en un lote mixto, solo los mensajes con problemas quedan en batchItemFailures."""
    procesados = []
    monkeypatch.setitem(modulo.MANEJADORES, "aviso", procesados.append)

    def explota(_mensaje):
        raise RuntimeError("falla de prueba")

    monkeypatch.setitem(modulo.MANEJADORES, "cancelacion", explota)
    evento = {
        "Records": [
            registro("ok", {"version": 1, "tipo": "aviso", "corte_id": "01JD"}),
            registro("sin-manejador", {"version": 1, "tipo": "recordatorio", "corte_id": "01JD"}),
            registro("explota", {"version": 1, "tipo": "cancelacion", "corte_id": "01JD"}),
            registro("no-json", "esto no es JSON"),
        ]
    }

    respuesta = handler(evento, None)

    assert fallidos(respuesta) == ["sin-manejador", "explota", "no-json"]
    assert procesados == [{"version": 1, "tipo": "aviso", "corte_id": "01JD"}]


def test_ca_00_13_el_log_no_incluye_el_cuerpo_del_mensaje(caplog):
    """CA-00.13 y CA-01.7: un fallo no escribe el cuerpo, que puede traer un correo."""
    caplog.set_level(logging.INFO)
    cuerpo = {"version": 1, "tipo": "confirmacion", "email": "ana@ejemplo.com", "barrios": []}

    handler({"Records": [registro("m1", cuerpo)]}, None)

    assert "ana@ejemplo.com" not in caplog.text
