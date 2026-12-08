"""Fechas: hora de Colombia en el formulario y en pantalla, UTC en la tabla (F02, CA-02.7)."""

from datetime import UTC, datetime

import pytest

from app.fechas import (
    a_texto_utc,
    desde_hora_colombia,
    mes_actual_y_siguiente,
    mes_de,
    para_formulario,
    para_mostrar,
)


def test_ca_02_7_hora_de_colombia_a_utc():
    """CA-02.7: 2026-12-10T08:00 en Colombia se guarda como 2026-12-10T13:00:00Z."""
    momento = desde_hora_colombia("2026-12-10T08:00")
    assert momento == datetime(2026, 12, 10, 13, 0, tzinfo=UTC)
    assert a_texto_utc(momento) == "2026-12-10T13:00:00Z"


def test_ca_02_7_acepta_segundos_del_campo_datetime_local():
    """CA-02.7: algunos navegadores envían los segundos en datetime-local."""
    assert desde_hora_colombia("2026-12-10T08:00:00") == datetime(2026, 12, 10, 13, tzinfo=UTC)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "mañana",
        "2026-13-01T08:00",
        "2026-12-10",
        "2026-12-10T08:00Z",
        "2026-12-10T08:00-05:00",
        "9999-12-31T23:00",
    ],
)
def test_ca_02_7_rechaza_formatos_que_no_son_hora_de_colombia_sin_zona(texto):
    """CA-02.7 (y CA-02.6): vacío, inválido, sin hora, con zona o fuera de rango en UTC lanzan
    ValueError."""
    with pytest.raises(ValueError):
        desde_hora_colombia(texto)


def test_ca_02_7_mes_del_inicio_en_utc():
    """CA-02.7: mes = YYYY-MM del inicio en UTC."""
    assert mes_de("2026-12-10T13:00:00Z") == "2026-12"


def test_ca_02_7_el_31_de_diciembre_en_la_noche_es_enero_en_utc():
    """CA-02.7: 31 de diciembre a las 20:00 en Colombia queda con mes = 2027-01."""
    inicio = a_texto_utc(desde_hora_colombia("2026-12-31T20:00"))
    assert inicio == "2027-01-01T01:00:00Z"
    assert mes_de(inicio) == "2027-01"


def test_ca_02_7_ida_y_vuelta_con_el_formulario():
    """CA-02.7 (y CA-02.8): el formulario de edición muestra la misma hora que se escribió."""
    texto_utc = a_texto_utc(desde_hora_colombia("2026-12-31T20:00"))
    assert para_formulario(texto_utc) == "2026-12-31T20:00"


@pytest.mark.parametrize(
    ("texto_utc", "esperado"),
    [
        ("2026-12-10T13:00:00Z", "10 de diciembre de 2026, 8:00 a. m."),
        ("2026-12-10T05:00:00Z", "10 de diciembre de 2026, 12:00 a. m."),
        ("2026-12-10T17:30:00Z", "10 de diciembre de 2026, 12:30 p. m."),
        ("2027-01-01T01:00:00Z", "31 de diciembre de 2026, 8:00 p. m."),
        ("2027-03-05T00:05:00Z", "4 de marzo de 2027, 7:05 p. m."),
    ],
)
def test_ca_02_7_se_muestra_en_hora_de_colombia(texto_utc, esperado):
    """CA-02.7 (y CA-02.3): las horas se muestran en hora de Colombia, en español."""
    assert para_mostrar(texto_utc) == esperado


@pytest.mark.parametrize(
    ("ahora", "meses"),
    [
        (datetime(2026, 12, 7, 15, tzinfo=UTC), ["2026-12", "2027-01"]),
        (datetime(2027, 1, 31, 23, tzinfo=UTC), ["2027-01", "2027-02"]),
        # 31 de diciembre a las 20:00 en Colombia ya es enero en UTC.
        (datetime(2027, 1, 1, 1, tzinfo=UTC), ["2027-01", "2027-02"]),
    ],
)
def test_ca_02_3_mes_actual_y_siguiente_en_utc(ahora, meses):
    """CA-02.3: /admin lista los cortes del mes actual y del siguiente, en UTC."""
    assert mes_actual_y_siguiente(ahora) == meses
