"""Consulta pública de cortes: GET / y GET /cortes (F04)."""

from datetime import UTC, datetime

import pytest

from app.cortes import (
    CANCELADO,
    PROGRAMADO,
    TEXTO_SERVICIO,
    Corte,
    en_curso,
    proximos,
)
from app.fechas import HORA_COLOMBIA, mes_anterior_actual_y_siguiente
from notificador.textos import SERVICIOS as SERVICIOS_DE_LOS_CORREOS

# 7 de diciembre de 2026, 10:00 en Colombia.
AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
TABLA_CORTES = "avisacorte-cortes"


def corte(corte_id: str, **cambios) -> Corte:
    valores = {
        "corte_id": corte_id,
        "servicio": "agua",
        "barrios": ["el-ingenio", "san-fernando-viejo"],
        "inicio": "2026-12-10T13:00:00Z",
        "fin": "2026-12-10T23:00:00Z",
        "descripcion": f"Corte {corte_id}",
        "estado": PROGRAMADO,
        "creado_por": "admin@avisacorte.local",
        "mes": "2026-12",
    }
    return Corte(**(valores | cambios))


# CA-04.4: ventana de la consulta


@pytest.mark.parametrize(
    ("ahora", "meses"),
    [
        (AHORA, ["2026-11", "2026-12", "2027-01"]),
        (datetime(2027, 1, 15, 12, 0, tzinfo=UTC), ["2026-12", "2027-01", "2027-02"]),
        (datetime(2026, 6, 30, 23, 59, tzinfo=UTC), ["2026-05", "2026-06", "2026-07"]),
        # 31 de diciembre a las 22:00 en Colombia ya es 1 de enero en UTC: manda el mes en UTC.
        (datetime(2026, 12, 31, 22, 0, tzinfo=HORA_COLOMBIA), ["2026-12", "2027-01", "2027-02"]),
    ],
    ids=["diciembre", "enero", "mitad-de-anio", "fin-de-anio-en-colombia"],
)
def test_ca_04_4_ventana_de_tres_meses(ahora, meses):
    """CA-04.4: se consultan el mes anterior, el actual y el siguiente, en UTC (como `mes`)."""
    assert mes_anterior_actual_y_siguiente(ahora) == meses


# CA-04.1: qué cortes son próximos y en qué orden


def test_ca_04_1_proximos_filtra_y_ordena():
    """CA-04.1: solo los programados cuyo fin no ha pasado, por inicio y luego por corte_id."""
    futuro = corte("B2", inicio="2026-12-10T13:00:00Z")
    empate = corte("B1", inicio="2026-12-10T13:00:00Z")
    en_marcha = corte("C1", inicio="2026-12-07T13:00:00Z", fin="2026-12-07T20:00:00Z")
    cancelado = corte("D1", estado=CANCELADO)
    terminado = corte("E1", inicio="2026-12-06T13:00:00Z", fin="2026-12-06T20:00:00Z")
    termina_ahora = corte("F1", inicio="2026-12-07T10:00:00Z", fin="2026-12-07T15:00:00Z")
    # Empezó el mes anterior y todavía no termina.
    cruza_el_mes = corte(
        "G1", inicio="2026-11-30T13:00:00Z", fin="2026-12-08T13:00:00Z", mes="2026-11"
    )

    resultado = proximos(
        [futuro, cancelado, terminado, empate, en_marcha, termina_ahora, cruza_el_mes], AHORA
    )

    assert [c.corte_id for c in resultado] == ["G1", "C1", "B1", "B2"]


def test_ca_04_1_en_curso():
    """CA-04.1: un corte está "En curso" desde su inicio hasta antes de su fin."""

    def entre(inicio, fin):
        return corte("A", inicio=f"2026-12-07T{inicio}:00Z", fin=f"2026-12-07T{fin}:00Z")

    assert en_curso(entre("13:00", "20:00"), AHORA)
    assert en_curso(entre("15:00", "20:00"), AHORA)  # empieza justo ahora
    assert not en_curso(entre("10:00", "15:00"), AHORA)  # termina justo ahora
    assert not en_curso(corte("A"), AHORA)  # todavía no empieza


def test_ca_04_1_texto_del_servicio_igual_a_los_correos():
    """CA-04.1: el servicio se escribe "agua" o "energía", igual que en los correos (F03)."""
    assert TEXTO_SERVICIO == SERVICIOS_DE_LOS_CORREOS == {"agua": "agua", "energia": "energía"}


# CA-04.5: filtro por barrio


def test_ca_04_5_proximos_filtra_por_barrio():
    """CA-04.5: con un barrio, solo los próximos cortes que lo incluyen, con las mismas reglas."""
    alameda = corte("A1", barrios=["alameda", "el-ingenio"])
    otro = corte("A2", barrios=["granada"])
    alameda_cancelado = corte("A3", barrios=["alameda"], estado=CANCELADO)

    cortes = [alameda, otro, alameda_cancelado]

    assert [c.corte_id for c in proximos(cortes, AHORA, barrio="alameda")] == ["A1"]
    assert [c.corte_id for c in proximos(cortes, AHORA, barrio="versalles")] == []
    assert [c.corte_id for c in proximos(cortes, AHORA)] == ["A1", "A2"]
