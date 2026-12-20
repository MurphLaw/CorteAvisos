"""Fechas de AvisaCorte: se guardan en UTC y se escriben y muestran en hora de Colombia.

Invariante 8 y specs/02-arquitectura.md: texto ISO 8601 en UTC con Z y precisión de segundos.
"""

from datetime import UTC, datetime, timedelta, timezone

# Colombia no tiene horario de verano: America/Bogota es siempre UTC-5. Un desfase fijo
# evita depender de la base de zonas horarias, que Windows y algunas imágenes no traen.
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


def a_texto_utc(momento: datetime) -> str:
    """ISO 8601 en UTC con Z (invariante 8)."""
    return momento.astimezone(UTC).strftime(_FORMATO_UTC)


def desde_texto_utc(texto_utc: str) -> datetime:
    return datetime.strptime(texto_utc, _FORMATO_UTC).replace(tzinfo=UTC)


def desde_hora_colombia(texto: str) -> datetime:
    """'2026-12-10T08:00' (campo datetime-local, sin zona) → datetime en UTC.

    Lanza ValueError si el texto no tiene fecha y hora, si trae zona o si en UTC se sale del
    rango de fechas (9999-12-31T23:00 en Colombia ya es el año 10000 en UTC).
    """
    if "T" not in texto:
        raise ValueError("Falta la hora")
    momento = datetime.fromisoformat(texto)
    if momento.tzinfo is not None:
        raise ValueError("La hora no debe traer zona")
    try:
        return momento.replace(tzinfo=HORA_COLOMBIA).astimezone(UTC)
    except OverflowError as error:
        raise ValueError("Fecha fuera de rango") from error


def mes_de(texto_utc: str) -> str:
    """YYYY-MM del momento en UTC: la clave del índice por-mes."""
    return desde_texto_utc(texto_utc).strftime("%Y-%m")


def mes_actual_y_siguiente(ahora: datetime) -> list[str]:
    """Meses (YYYY-MM, en UTC) que lista /admin (CA-02.3)."""
    actual = ahora.astimezone(UTC)
    anio, mes = (actual.year + 1, 1) if actual.month == 12 else (actual.year, actual.month + 1)
    return [actual.strftime("%Y-%m"), f"{anio:04d}-{mes:02d}"]


def mes_anterior_actual_y_siguiente(ahora: datetime) -> list[str]:
    """Meses (YYYY-MM, en UTC) de la consulta pública (F04, CA-04.4). Incluye el anterior porque
    un corte que empezó el mes pasado puede seguir en curso."""
    actual = ahora.astimezone(UTC)
    indice = actual.year * 12 + actual.month - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in (indice - 1, indice, indice + 1)]


def para_formulario(texto_utc: str) -> str:
    """Valor de un campo datetime-local en hora de Colombia: '2026-12-10T08:00'."""
    return desde_texto_utc(texto_utc).astimezone(HORA_COLOMBIA).strftime("%Y-%m-%dT%H:%M")


def para_mostrar(texto_utc: str) -> str:
    """'10 de diciembre de 2026, 8:00 a. m.' en hora de Colombia, sin depender de locale."""
    local = desde_texto_utc(texto_utc).astimezone(HORA_COLOMBIA)
    hora = local.hour % 12 or 12
    sufijo = "a. m." if local.hour < 12 else "p. m."
    fecha = f"{local.day} de {_MESES[local.month - 1]} de {local.year}"
    return f"{fecha}, {hora}:{local.minute:02d} {sufijo}"
