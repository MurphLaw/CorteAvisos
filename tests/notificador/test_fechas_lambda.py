"""CA-03.9: la Lambda muestra las fechas de los correos igual que la app, en hora de Colombia.

La Lambda tiene su propia copia (no puede importar app/); estas pruebas usan los ejemplos de
tests/test_fechas.py y comparan las dos copias.
"""

import pytest

from app import fechas as fechas_app
from notificador import fechas as fechas_lambda

EJEMPLOS_PARA_MOSTRAR = [
    ("2026-12-10T13:00:00Z", "10 de diciembre de 2026, 8:00 a. m."),
    ("2026-12-10T05:00:00Z", "10 de diciembre de 2026, 12:00 a. m."),
    ("2026-12-10T17:30:00Z", "10 de diciembre de 2026, 12:30 p. m."),
    ("2027-01-01T01:00:00Z", "31 de diciembre de 2026, 8:00 p. m."),
    ("2027-03-05T00:05:00Z", "4 de marzo de 2027, 7:05 p. m."),
]


@pytest.mark.parametrize(("texto_utc", "esperado"), EJEMPLOS_PARA_MOSTRAR)
def test_ca_03_9_inicio_y_fin_en_hora_de_colombia(texto_utc, esperado):
    """CA-03.9: inicio y fin con el formato de la app (`3 de diciembre de 2026, 8:00 a. m.`)."""
    assert fechas_lambda.para_mostrar(texto_utc) == esperado


@pytest.mark.parametrize(
    "texto_utc",
    [
        "2026-01-01T04:59:59Z",
        "2026-06-15T12:00:00Z",
        "2026-12-03T13:00:00Z",
        "2026-12-31T23:59:00Z",
        "2028-02-29T17:45:00Z",
    ],
)
def test_ca_03_9_misma_fecha_que_la_app(texto_utc):
    """CA-03.9: las dos copias de para_mostrar coinciden."""
    assert fechas_lambda.para_mostrar(texto_utc) == fechas_app.para_mostrar(texto_utc)


@pytest.mark.parametrize(
    ("texto_utc", "esperado"),
    [
        ("2026-12-03T13:00:00Z", "3 de diciembre"),
        # 31 de diciembre a las 20:00 en Colombia: en UTC ya es el 1 de enero del año siguiente.
        ("2027-01-01T01:00:00Z", "31 de diciembre"),
        # 23:30 del 4 de marzo en Colombia es el 5 de marzo en UTC.
        ("2027-03-05T04:30:00Z", "4 de marzo"),
    ],
)
def test_ca_03_9_dia_del_asunto_en_hora_de_colombia(texto_utc, esperado):
    """CA-03.9: la fecha del asunto es el día del inicio en hora de Colombia, sin año."""
    assert fechas_lambda.dia_para_asunto(texto_utc) == esperado
