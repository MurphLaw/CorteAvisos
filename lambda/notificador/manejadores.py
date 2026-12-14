"""Manejadores de los mensajes de la cola avisacorte-avisos (F03).

Cada manejador recibe el mensaje ya validado en su forma general (JSON, version y tipo) y las
Dependencias. Si le falta un campo del contrato lanza MensajeInvalido (CA-03.2).
"""

import json
import logging

from notificador.correo import enmascarar
from notificador.datos import confirmados, nombres_de_barrios, obtener_corte
from notificador.dependencias import Dependencias
from notificador.textos import correo_confirmacion, correo_corte
from notificador.tokens import firmar_baja, firmar_confirmacion

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


PROGRAMADO = "programado"
CANCELADO = "cancelado"
_LOTE_SQS = 10  # máximo de entradas por SendMessageBatch
PLANTILLAS = ("aviso", "recordatorio", "cancelacion")


class MensajeInvalido(Exception):
    """El mensaje no cumple el contrato de specs/02-arquitectura.md; el texto es el motivo."""


class CorteInexistente(Exception):
    """El corte_id no está en la tabla: error de F02 o de los datos (CA-03.7)."""


class CorreosSinEncolar(Exception):
    """SendMessageBatch rechazó alguna entrada (CA-03.8)."""


def _texto(mensaje: dict, campo: str) -> str:
    valor = mensaje.get(campo)
    if not isinstance(valor, str) or not valor:
        raise MensajeInvalido(f"falta {campo} o no es texto")
    return valor


def _lista_de_textos(mensaje: dict, campo: str) -> list[str]:
    valor = mensaje.get(campo)
    if not isinstance(valor, list) or not valor or not all(isinstance(v, str) for v in valor):
        raise MensajeInvalido(f"{campo} debe ser una lista no vacía de textos")
    return valor


def _enviar(
    deps: Dependencias,
    email: str,
    asunto: str,
    texto: str,
    plantilla: str,
    corte_id: str | None = None,
) -> None:
    """Envía respetando el ritmo (CA-03.12) y deja la línea de "correos enviados" (CA-03.16)."""
    deps.ritmo.esperar_turno()
    deps.correo.enviar(email, asunto, texto)
    del_corte = f" (corte {corte_id})" if corte_id else ""
    log.info("Correo %s enviado a %s%s", plantilla, enmascarar(email), del_corte)


def confirmacion(mensaje: dict, deps: Dependencias) -> None:
    """Correo con el enlace de confirmación, firmado en el momento del envío (CA-03.3)."""
    email = _texto(mensaje, "email")
    barrios = _lista_de_textos(mensaje, "barrios")
    nombres = nombres_de_barrios(deps.dynamodb, deps.tabla_barrios, barrios)
    token = firmar_confirmacion(deps.clave, email, barrios, deps.reloj())
    asunto, texto = correo_confirmacion(nombres, f"{deps.url_publica}/confirmar?token={token}")
    _enviar(deps, email, asunto, texto, "confirmacion")


def _estado_esperado(tipo: str) -> str:
    """Una cancelación solo sale de un corte cancelado; aviso y recordatorio, de uno programado."""
    return CANCELADO if tipo == "cancelacion" else PROGRAMADO


def _encolar_correos(deps: Dependencias, tipo: str, corte_id: str, correos: list[str]) -> None:
    for inicio in range(0, len(correos), _LOTE_SQS):
        lote = correos[inicio : inicio + _LOTE_SQS]
        entradas = [
            {
                "Id": str(i),
                "MessageBody": json.dumps(
                    {
                        "version": 1,
                        "tipo": "correo",
                        "plantilla": tipo,
                        "corte_id": corte_id,
                        "email": email,
                    }
                ),
            }
            for i, email in enumerate(lote)
        ]
        respuesta = deps.sqs.send_message_batch(QueueUrl=deps.cola_url, Entries=entradas)
        if respuesta.get("Failed"):
            # Lo ya encolado se queda: un reintento puede repetir correos (decisión 4).
            raise CorreosSinEncolar(f"{len(respuesta['Failed'])} sin encolar")


def _leer_corte(deps: Dependencias, corte_id: str, tipo: str):
    corte = obtener_corte(deps.dynamodb, deps.tabla_cortes, corte_id)
    if corte is None:
        log.error("El corte %s del mensaje %s no existe", corte_id, tipo)
        raise CorteInexistente(corte_id)
    return corte


def fan_out(mensaje: dict, deps: Dependencias) -> None:
    """aviso, recordatorio o cancelacion → un `correo` por suscriptor confirmado (CA-03.4)."""
    tipo = mensaje["tipo"]
    corte_id = _texto(mensaje, "corte_id")
    corte = _leer_corte(deps, corte_id, tipo)
    if corte.estado != _estado_esperado(tipo):
        log.info("Sin correos de %s del corte %s: el corte está %s", tipo, corte_id, corte.estado)
        return

    # dict.fromkeys quita repetidos y conserva el orden (CA-03.4).
    correos = list(
        dict.fromkeys(
            email
            for barrio_id in corte.barrios
            for email in confirmados(deps.dynamodb, deps.tabla_suscripciones, barrio_id)
        )
    )
    _encolar_correos(deps, tipo, corte_id, correos)
    log.info("Fan-out de %s del corte %s: %d destinatarios", tipo, corte_id, len(correos))


def correo(mensaje: dict, deps: Dependencias) -> None:
    """Envía un aviso, recordatorio o cancelación con los datos actuales del corte (CA-03.9)."""
    plantilla = mensaje.get("plantilla")
    if plantilla not in PLANTILLAS:
        raise MensajeInvalido("plantilla desconocida")
    corte_id = _texto(mensaje, "corte_id")
    email = _texto(mensaje, "email")
    corte = _leer_corte(deps, corte_id, f"correo {plantilla}")
    # La cola no garantiza el orden: un aviso viejo no sale después de la cancelación (CA-03.10).
    if corte.estado != _estado_esperado(plantilla):
        log.info(
            "Correo %s del corte %s no enviado: el corte está %s", plantilla, corte_id, corte.estado
        )
        return
    nombres = nombres_de_barrios(deps.dynamodb, deps.tabla_barrios, corte.barrios)
    enlace_baja = f"{deps.url_publica}/baja?token={firmar_baja(deps.clave, email)}"
    asunto, texto = correo_corte(plantilla, corte, nombres, enlace_baja)
    _enviar(deps, email, asunto, texto, plantilla, corte_id)
