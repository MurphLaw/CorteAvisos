"""ULID de los cortes (F02, CA-02.4)."""

import re
from datetime import UTC, datetime, timedelta

from app.ulid import nuevo_ulid

AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
CROCKFORD = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")


def test_ca_02_4_ulid_de_26_caracteres_en_base32_de_crockford():
    """CA-02.4: corte_id es un ULID: 26 caracteres sin I, L, O ni U."""
    assert CROCKFORD.match(nuevo_ulid(AHORA))


def test_ca_02_4_los_10_primeros_caracteres_codifican_el_tiempo():
    """CA-02.4: ejemplo de la especificación de ULID (1469918176385 ms → 01ARYZ6S41)."""
    momento = datetime.fromtimestamp(1469918176.385, tz=UTC)
    assert nuevo_ulid(momento)[:10] == "01ARYZ6S41"


def test_ca_02_4_ulid_ordenado_por_tiempo_y_sin_repetidos():
    """CA-02.4: un ULID posterior es mayor; dos del mismo milisegundo son distintos."""
    assert nuevo_ulid(AHORA) < nuevo_ulid(AHORA + timedelta(milliseconds=1))
    assert len({nuevo_ulid(AHORA) for _ in range(100)}) == 100
