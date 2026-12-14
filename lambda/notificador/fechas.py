"""Fechas de los correos: se guardan en UTC y se muestran en hora de Colombia (invariante 8).

Copia de la parte de app/fechas.py que usan los correos (F03, CA-03.9): la Lambda no puede
importar app/ (CA-00.17). tests/notificador/test_fechas_lambda.py compara las dos copias.
"""

from datetime import UTC, datetime, timedelta, timezone

# Colombia no tiene horario de verano: America/Bogota es siempre UTC-5.
HORA_COLOMBIA = timezone(timedelta(hours=-5))

_FORMATO_UTC = "%Y-%m-%dT%H:%M:%SZ"
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def desde_texto_utc(texto_utc: str) -> datetime:
    return datetime.strptime(texto_utc, _FORMATO_UTC).replace(tzinfo=UTC)


def _en_colombia(texto_utc: str) -> datetime:
    return desde_texto_utc(texto_utc).astimezone(HORA_COLOMBIA)


def para_mostrar(texto_utc: str) -> str:
    """'10 de diciembre de 2026, 8:00 a. m.' en hora de Colombia, sin depender de locale."""
    local = _en_colombia(texto_utc)
    hora = local.hour % 12 or 12
    sufijo = "a. m." if local.hour < 12 else "p. m."
    fecha = f"{local.day} de {_MESES[local.month - 1]} de {local.year}"
    return f"{fecha}, {hora}:{local.minute:02d} {sufijo}"


def dia_para_asunto(texto_utc: str) -> str:
    """'3 de diciembre': el día en hora de Colombia, para el asunto de los correos."""
    local = _en_colombia(texto_utc)
    return f"{local.day} de {_MESES[local.month - 1]}"
