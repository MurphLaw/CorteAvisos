"""Panel de cortes /admin (F02), en local con el administrador simulado y moto."""

import re
from datetime import UTC, datetime

import pytest

from app.cortes import CANCELADO, PROGRAMADO, Corte, Cortes

TABLA_CORTES = "avisacorte-cortes"
# 7 de diciembre de 2026, 10:00 en Colombia.
AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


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


@pytest.fixture
def admin(entorno_local):
    """Entorno local con el reloj fijo en AHORA y un repositorio para sembrar cortes."""
    entorno_local.app.state.reloj = lambda: AHORA
    entorno_local.cortes = Cortes(entorno_local.dynamodb, TABLA_CORTES)
    return entorno_local


# CA-02.3: lista


def test_ca_02_3_lista_los_cortes_del_mes_actual_y_del_siguiente_por_inicio(admin):
    """CA-02.3: solo el mes actual y el siguiente (UTC), ordenados por inicio."""
    admin.cortes.crear(
        corte("ENERO", inicio="2027-01-05T13:00:00Z", fin="2027-01-05T20:00:00Z", mes="2027-01")
    )
    admin.cortes.crear(corte("TARDE", inicio="2026-12-20T13:00:00Z", fin="2026-12-20T20:00:00Z"))
    admin.cortes.crear(corte("TEMPRANO", inicio="2026-12-08T13:00:00Z", fin="2026-12-08T20:00:00Z"))
    admin.cortes.crear(
        corte("FEBRERO", inicio="2027-02-01T13:00:00Z", fin="2027-02-01T20:00:00Z", mes="2027-02")
    )
    admin.cortes.crear(
        corte("NOVIEMBRE", inicio="2026-11-20T13:00:00Z", fin="2026-11-20T20:00:00Z", mes="2026-11")
    )

    respuesta = admin.cliente.get("/admin")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    html = respuesta.text
    posiciones = [html.index(f"Corte {i}") for i in ("TEMPRANO", "TARDE", "ENERO")]
    assert posiciones == sorted(posiciones)
    assert "Corte FEBRERO" not in html
    assert "Corte NOVIEMBRE" not in html


def test_ca_02_3_muestra_servicio_barrios_horas_de_colombia_fuente_y_estado(admin):
    """CA-02.3: servicio, nombres de barrios, inicio y fin en hora de Colombia, fuente, estado."""
    admin.cortes.crear(
        corte(
            "CON-FUENTE",
            servicio="energia",
            fuente_url="https://www.emcali.com.co/anuncio",
            descripcion="Cambio de transformador",
        )
    )

    html = admin.cliente.get("/admin").text

    assert "Energía" in html
    assert "El Ingenio" in html and "San Fernando Viejo" in html
    assert "10 de diciembre de 2026, 8:00 a. m." in html
    assert "10 de diciembre de 2026, 6:00 p. m." in html
    assert "Cambio de transformador" in html
    assert 'href="https://www.emcali.com.co/anuncio"' in html
    assert "programado" in html


def test_ca_02_3_editar_y_cancelar_solo_donde_se_puede(admin):
    """CA-02.3 y CA-02.10: enlaces según editable y cancelable."""
    admin.cortes.crear(corte("FUTURO"))
    admin.cortes.crear(corte("EN-CURSO", inicio="2026-12-07T13:00:00Z", fin="2026-12-07T20:00:00Z"))
    admin.cortes.crear(
        corte("TERMINADO", inicio="2026-12-02T13:00:00Z", fin="2026-12-02T20:00:00Z")
    )
    admin.cortes.crear(corte("CANCELADO", estado=CANCELADO))

    html = admin.cliente.get("/admin").text

    def editar(i):
        return f'href="/admin/cortes/{i}"' in html

    def cancelar(i):
        return f'action="/admin/cortes/{i}/cancelar"' in html

    assert editar("FUTURO") and cancelar("FUTURO")
    assert not editar("EN-CURSO") and cancelar("EN-CURSO")
    assert not editar("TERMINADO") and not cancelar("TERMINADO")
    assert not editar("CANCELADO") and not cancelar("CANCELADO")
    assert "cancelado" in html


def test_ca_02_3_sin_cortes_muestra_la_lista_vacia(admin):
    """CA-02.3: sin cortes en los dos meses, la página dice que no hay y muestra el formulario."""
    html = admin.cliente.get("/admin").text
    assert "No hay cortes" in html
    assert 'action="/admin/cortes"' in html


def test_ca_02_3_formulario_de_corte_nuevo_con_barrios_por_comuna(admin):
    """CA-02.3: formulario con servicio, casillas de barrios por comuna, fechas y textos."""
    html = admin.cliente.get("/admin").text

    formulario = html[html.index('action="/admin/cortes"') :]
    assert 'method="post"' in html
    assert re.search(r'<select name="servicio"', formulario)
    assert 'value="agua"' in formulario and 'value="energia"' in formulario
    for campo in ("inicio", "fin"):
        assert f'type="datetime-local" name="{campo}"' in formulario
    assert 'name="descripcion"' in formulario and 'name="fuente_url"' in formulario
    casillas = re.findall(r'type="checkbox" name="barrios" value="([^"]+)"', formulario)
    assert sorted(casillas) == sorted(
        ["alameda", "el-ingenio", "san-fernando-viejo", "granada", "versalles", "el-lido"]
    )
    comunas = re.findall(r"<summary>Comuna (\d+)</summary>", formulario)
    assert comunas == ["2", "9", "17", "19"]


def test_ca_02_3_la_lista_usa_el_indice_por_mes_y_nunca_un_scan_de_cortes(admin, monkeypatch):
    """CA-02.3 (y CA-04.4): Query en por-mes; ningún Scan de avisacorte-cortes."""
    admin.cortes.crear(corte("UNO"))
    cliente = admin.app.state.dynamodb
    llamadas = []
    for operacion in ("scan", "query"):
        original = getattr(cliente, operacion)

        def espia(*args, _original=original, _operacion=operacion, **parametros):
            llamadas.append((_operacion, parametros["TableName"], parametros.get("IndexName")))
            return _original(*args, **parametros)

        monkeypatch.setattr(cliente, operacion, espia)

    assert admin.cliente.get("/admin").status_code == 200

    assert ("query", TABLA_CORTES, "por-mes") in llamadas
    assert not [c for c in llamadas if c[0] == "scan" and c[1] == TABLA_CORTES]
