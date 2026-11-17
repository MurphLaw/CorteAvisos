"""notificador-local: en docker compose hace lo que en AWS hace el mapeo SQS → Lambda.

Lee la cola de ElasticMQ, arma el evento con el formato de SQS para Lambda, llama al mismo
handler y borra solo los mensajes que no quedan en batchItemFailures. Los fallidos vuelven
a la cola al vencer su visibilidad, igual que en AWS. Solo corre con APP_ENV=local.

Uso: python -m notificador.local
"""

import logging
import os
import sys
from collections.abc import Callable

import boto3

from notificador import handler as modulo_handler
from notificador.correo import correo_desde_entorno
from notificador.handler import handler as handler_lambda

log = logging.getLogger(__name__)


def una_vuelta(
    sqs, cola_url: str, handler: Callable[[dict, object], dict] = handler_lambda, espera: int = 20
) -> int:
    """Lee hasta 10 mensajes, los procesa y devuelve cuántos recibió."""
    mensajes = sqs.receive_message(
        QueueUrl=cola_url, MaxNumberOfMessages=10, WaitTimeSeconds=espera, AttributeNames=["All"]
    ).get("Messages", [])
    if not mensajes:
        return 0

    evento = {
        "Records": [
            {
                "messageId": m["MessageId"],
                "receiptHandle": m["ReceiptHandle"],
                "body": m["Body"],
                "attributes": m.get("Attributes", {}),
                "messageAttributes": {},
                "md5OfBody": m.get("MD5OfBody"),
                "eventSource": "aws:sqs",
            }
            for m in mensajes
        ]
    }
    respuesta = handler(evento, None)

    fallidos = {f["itemIdentifier"] for f in respuesta.get("batchItemFailures", [])}
    procesados = [m for m in mensajes if m["MessageId"] not in fallidos]
    if procesados:
        sqs.delete_message_batch(
            QueueUrl=cola_url,
            Entries=[
                {"Id": str(i), "ReceiptHandle": m["ReceiptHandle"]}
                for i, m in enumerate(procesados)
            ],
        )
    log.info("Vuelta: %d recibidos, %d fallidos", len(mensajes), len(fallidos))
    return len(mensajes)


def preparar() -> tuple:
    """Elige el correo local para los manejadores y arma el cliente de la cola."""
    if os.environ.get("APP_ENV") != "local":
        sys.exit("notificador-local solo corre con APP_ENV=local; en AWS la cola invoca la Lambda.")
    modulo_handler.CORREO = correo_desde_entorno()
    sqs = boto3.client(
        "sqs",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        endpoint_url=os.environ["SQS_ENDPOINT"],
    )
    return sqs, os.environ["COLA_AVISOS_URL"]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    sqs, cola_url = preparar()
    log.info("Escuchando %s con correo %s", cola_url, type(modulo_handler.CORREO).__name__)
    while True:
        una_vuelta(sqs, cola_url)


if __name__ == "__main__":
    main()
