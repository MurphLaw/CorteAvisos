"""Lambda avisacorte-notificador: recibe lotes de la cola avisacorte-avisos.

Responde con el formato de respuesta parcial de SQS (ReportBatchItemFailures): solo los
mensajes en batchItemFailures vuelven a la cola. Los manejadores por tipo llegan con F03.
"""

import json
import logging
from collections.abc import Callable

from notificador.correo import Correo

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

# tipo de mensaje → función que lo procesa. Vacío hasta F03.
MANEJADORES: dict[str, Callable[[dict], None]] = {}

# Adaptador de correo que usan los manejadores. Se elige una vez:
# notificador-local lo fija al arrancar (CA-00.15); en AWS lo fija F03 al cargar la Lambda.
CORREO: Correo | None = None


def procesar(registro: dict) -> bool:
    """Procesa un mensaje; devuelve False si debe reintentarse. Nunca registra el cuerpo."""
    message_id = registro.get("messageId")
    try:
        mensaje = json.loads(registro["body"])
        tipo = mensaje.get("tipo")
        manejador = MANEJADORES.get(tipo)
        if manejador is None:
            log.error("Mensaje %s con tipo sin manejador: %s", message_id, tipo)
            return False
        manejador(mensaje)
        return True
    except Exception as error:
        log.error("Mensaje %s falló: %s", message_id, type(error).__name__)
        return False


def handler(event: dict, context) -> dict:
    fallidos = [r["messageId"] for r in event.get("Records", []) if not procesar(r)]
    return {"batchItemFailures": [{"itemIdentifier": m} for m in fallidos]}
