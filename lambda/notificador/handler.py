"""Lambda avisacorte-notificador: recibe lotes de la cola avisacorte-avisos.

Responde con el formato de respuesta parcial de SQS (ReportBatchItemFailures): solo los
mensajes en batchItemFailures vuelven a la cola, y tras 3 recepciones pasan a la DLQ.
Un mensaje inválido también se reporta como fallido, para que quede en la DLQ (CA-03.1).
"""

import json
import logging
import os
from collections.abc import Callable

from botocore.exceptions import ClientError

from notificador import manejadores
from notificador.dependencias import Dependencias, desde_entorno
from notificador.manejadores import MensajeInvalido

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# tipo de mensaje → función que lo procesa con las Dependencias.
MANEJADORES: dict[str, Callable[[dict, Dependencias], None]] = {
    "confirmacion": manejadores.confirmacion,
    "aviso": manejadores.fan_out,
    "recordatorio": manejadores.fan_out,
    "cancelacion": manejadores.fan_out,
    "correo": manejadores.correo,
}

# Se arman una vez por contenedor, en la primera invocación (CA-03.14, CA-03.15).
# notificador-local y las pruebas las fijan antes.
DEPENDENCIAS: Dependencias | None = None


def dependencias() -> Dependencias:
    global DEPENDENCIAS
    if DEPENDENCIAS is None:
        DEPENDENCIAS = desde_entorno(os.environ)
    return DEPENDENCIAS


def _manejador(cuerpo: str) -> tuple[Callable[[dict, Dependencias], None], dict]:
    """Valida la forma general del mensaje (CA-03.1); lanza MensajeInvalido con el motivo."""
    try:
        mensaje = json.loads(cuerpo)
    except ValueError as error:
        raise MensajeInvalido("no es JSON") from error
    if not isinstance(mensaje, dict):
        raise MensajeInvalido("no es un objeto JSON")
    version = mensaje.get("version")
    # bool es subclase de int: true no es la versión 1.
    if type(version) is not int or version != 1:
        raise MensajeInvalido("version distinta de 1")
    tipo = mensaje.get("tipo")
    manejador = MANEJADORES.get(tipo) if isinstance(tipo, str) else None
    if manejador is None:
        raise MensajeInvalido(f"tipo desconocido: {str(tipo)[:40]!r}")
    return manejador, mensaje


def procesar(registro: dict, deps: Dependencias) -> bool:
    """Procesa un mensaje; devuelve False si debe reintentarse. Nunca registra el cuerpo."""
    message_id = registro.get("messageId")
    try:
        manejador, mensaje = _manejador(registro["body"])
        manejador(mensaje, deps)
        return True
    except MensajeInvalido as error:
        log.error("Mensaje %s inválido: %s", message_id, error)
    except ClientError as error:
        codigo = error.response.get("Error", {}).get("Code")
        log.error("Mensaje %s falló en %s: %s", message_id, error.operation_name, codigo)
    except Exception as error:
        log.error("Mensaje %s falló: %s", message_id, type(error).__name__)
    return False


def handler(event: dict, context) -> dict:
    deps = dependencias()
    fallidos = [r["messageId"] for r in event.get("Records", []) if not procesar(r, deps)]
    return {"batchItemFailures": [{"itemIdentifier": m} for m in fallidos]}
