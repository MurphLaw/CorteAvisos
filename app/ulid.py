"""ULID para corte_id (F02, CA-02.4): 48 bits de tiempo en ms y 80 bits aleatorios.

Se ordena por tiempo y no necesita coordinación entre tareas. Biblioteca estándar.
"""

import secrets
from datetime import datetime

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def nuevo_ulid(ahora: datetime) -> str:
    milisegundos = int(ahora.timestamp() * 1000)
    valor = (milisegundos << 80) | secrets.randbits(80)
    caracteres = []
    for _ in range(26):
        valor, resto = divmod(valor, 32)
        caracteres.append(_CROCKFORD[resto])
    return "".join(reversed(caracteres))
