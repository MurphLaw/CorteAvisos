"""Validación del formulario de corte de /admin (F02-T03)."""

from datetime import UTC, datetime

import pytest

from app.formulario_corte import DatosCorte, validar_corte

# 7 de diciembre de 2026, 10:00 en Colombia.
AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


class CatalogoFalso:
    def __init__(self, ids):
        self._ids = set(ids)

    def faltantes(self, barrio_ids):
        return [b for b in barrio_ids if b not in self._ids]


CATALOGO = CatalogoFalso(["el-ingenio", "san-fernando-viejo", "alameda"])


def campos(**cambios) -> dict:
    valores = {
        "servicio": "agua",
        "barrios": ["el-ingenio", "san-fernando-viejo"],
        "inicio": "2026-12-10T08:00",
        "fin": "2026-12-10T18:00",
        "descripcion": "Mantenimiento de redes",
        "fuente_url": "https://www.emcali.com.co/anuncio",
    }
    return valores | cambios


def test_ca_02_7_formulario_valido_con_fechas_en_utc():
    """CA-02.7: las horas de Colombia del formulario salen en UTC, sin errores."""
    datos, errores = validar_corte(campos(), CATALOGO, AHORA)

    assert errores == {}
    assert datos == DatosCorte(
        servicio="agua",
        barrios=["el-ingenio", "san-fernando-viejo"],
        inicio="2026-12-10T13:00:00Z",
        fin="2026-12-10T23:00:00Z",
        descripcion="Mantenimiento de redes",
        fuente_url="https://www.emcali.com.co/anuncio",
    )


def test_ca_02_4_quita_barrios_repetidos_conservando_el_orden():
    """CA-02.4: barrios sin repetidos, en el orden en que llegaron."""
    datos, _ = validar_corte(campos(barrios=["alameda", "el-ingenio", "alameda"]), CATALOGO, AHORA)
    assert datos.barrios == ["alameda", "el-ingenio"]


def test_ca_02_6_fuente_url_es_opcional():
    """CA-02.6: sin fuente (vacía o con espacios) el corte es válido y no la guarda."""
    datos, errores = validar_corte(campos(fuente_url="  "), CATALOGO, AHORA)
    assert errores == {}
    assert datos.fuente_url is None


def test_ca_02_6_quita_espacios_alrededor_de_descripcion_y_fuente():
    """CA-02.6: se guardan los textos sin espacios alrededor."""
    datos, _ = validar_corte(
        campos(descripcion="  Obras  ", fuente_url=" http://a.example "), CATALOGO, AHORA
    )
    assert (datos.descripcion, datos.fuente_url) == ("Obras", "http://a.example")


def test_ca_02_6_acepta_textos_de_500_caracteres():
    """CA-02.6: 500 caracteres es el máximo permitido, no un error."""
    url = "https://a.example/" + "x" * 482
    datos, errores = validar_corte(campos(descripcion="d" * 500, fuente_url=url), CATALOGO, AHORA)
    assert errores == {}
    assert len(datos.fuente_url) == 500


def test_ca_02_6_un_salto_de_linea_del_navegador_cuenta_como_un_caracter():
    """CA-02.6: el navegador cuenta cada salto como uno para maxlength, pero lo envía como CRLF."""
    descripcion = ("d" * 99 + "\r\n") * 4 + "d" * 100  # 500 caracteres para el navegador

    datos, errores = validar_corte(campos(descripcion=descripcion), CATALOGO, AHORA)

    assert errores == {}
    assert datos.descripcion == ("d" * 99 + "\n") * 4 + "d" * 100


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"servicio": "gas"}, "servicio"),
        ({"servicio": ""}, "servicio"),
        ({"barrios": []}, "barrios"),
        ({"barrios": ["el-ingenio", "no-existe"]}, "barrios"),
        ({"inicio": ""}, "inicio"),
        ({"inicio": "mañana"}, "inicio"),
        ({"fin": ""}, "fin"),
        ({"fin": "2026-12-10"}, "fin"),
        ({"inicio": "9999-12-31T23:00"}, "inicio"),
        ({"fin": "9999-12-31T23:00"}, "fin"),
        ({"inicio": "2026-12-06T08:00", "fin": "2026-12-06T18:00"}, "inicio"),
        ({"inicio": "2026-12-07T10:00"}, "inicio"),
        ({"fin": "2026-12-10T08:00"}, "fin"),
        ({"fin": "2026-12-10T07:00"}, "fin"),
        ({"descripcion": ""}, "descripcion"),
        ({"descripcion": "   "}, "descripcion"),
        ({"descripcion": "d" * 501}, "descripcion"),
        ({"fuente_url": "ftp://a.example"}, "fuente_url"),
        ({"fuente_url": "www.emcali.com.co"}, "fuente_url"),
        ({"fuente_url": "https://a.example/" + "x" * 483}, "fuente_url"),
    ],
)
def test_ca_02_6_formulario_invalido_da_error_en_el_campo(cambios, campo):
    """CA-02.6: cada caso inválido da un mensaje en español en su campo y ningún dato."""
    datos, errores = validar_corte(campos(**cambios), CATALOGO, AHORA)

    assert datos is None
    assert list(errores) == [campo]
    assert errores[campo]


def test_ca_02_6_reporta_todos_los_campos_con_error_a_la_vez():
    """CA-02.6: el formulario muestra cada error junto a su campo, no solo el primero."""
    datos, errores = validar_corte(
        campos(servicio="gas", barrios=[], descripcion=""), CATALOGO, AHORA
    )
    assert datos is None
    assert set(errores) == {"servicio", "barrios", "descripcion"}


def test_ca_02_6_un_barrio_desconocido_no_se_repite_en_el_mensaje():
    """CA-02.6: el mensaje no copia lo que llegó en el formulario."""
    _, errores = validar_corte(campos(barrios=["<script>" * 20]), CATALOGO, AHORA)
    assert "<script>" not in errores["barrios"]
