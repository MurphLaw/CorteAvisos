"""Aspecto visual oscuro y selector de fecha y hora (F06)."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.cortes import PROGRAMADO, Corte, Cortes

PLANTILLAS = Path(__file__).resolve().parents[1] / "app" / "plantillas"
# 7 de diciembre de 2026, 10:00 en Colombia: el corte de abajo todavía se puede editar.
AHORA = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

PAGINAS = [
    "/",
    "/cortes?barrio=el-ingenio",
    "/cortes?barrio=no-existe",
    "/confirmar?token=roto",
    "/baja?token=roto",
    "/admin",
    "/admin/cortes/FUTURO",
]


@pytest.fixture
def paginas(entorno_local):
    """Todas las páginas de PAGINAS, con un corte editable sembrado para /admin."""
    entorno_local.app.state.reloj = lambda: AHORA
    Cortes(entorno_local.dynamodb, "avisacorte-cortes").crear(
        Corte(
            corte_id="FUTURO",
            servicio="agua",
            barrios=["el-ingenio"],
            inicio="2026-12-10T13:07:00Z",
            fin="2026-12-10T23:00:00Z",
            descripcion="Corte futuro",
            estado=PROGRAMADO,
            creado_por="admin@avisacorte.local",
            mes="2026-12",
        )
    )
    respuestas = {ruta: entorno_local.cliente.get(ruta) for ruta in PAGINAS}
    for ruta, respuesta in respuestas.items():
        assert respuesta.status_code in (200, 400), (ruta, respuesta.status_code)
    return {ruta: respuesta.text for ruta, respuesta in respuestas.items()}


def _variables_de_color() -> dict[str, str]:
    base = (PLANTILLAS / "base.html").read_text(encoding="utf-8")
    raiz = re.search(r":root\s*\{(.*?)\}", base, re.DOTALL)
    assert raiz, "base.html no define las variables en :root"
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})\s*;", raiz.group(1)))


def _luminancia(color: str) -> float:
    canales = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lineales = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    rojo, verde, azul = lineales
    return 0.2126 * rojo + 0.7152 * verde + 0.0722 * azul


def contraste(uno: str, otro: str) -> float:
    claro, oscuro = sorted((_luminancia(uno), _luminancia(otro)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


# CA-06.1: esquema oscuro en todas las páginas


def test_ca_06_1_todas_las_paginas_extienden_base():
    """CA-06.1: cada página completa hereda los estilos de base.html."""
    paginas = [p for p in PLANTILLAS.glob("*.html") if not p.name.startswith("_")]
    paginas.remove(PLANTILLAS / "base.html")
    assert paginas
    for pagina in paginas:
        assert pagina.read_text(encoding="utf-8").startswith('{% extends "base.html" %}'), pagina


def test_ca_06_1_las_paginas_declaran_el_esquema_oscuro(paginas):
    """CA-06.1: meta color-scheme y las variables de color en cada página servida."""
    for ruta, html in paginas.items():
        assert '<meta name="color-scheme" content="dark">' in html, ruta
        assert "color-scheme: dark" in html and "var(--fondo)" in html, ruta


# CA-06.2: sin recursos externos


def test_ca_06_2_las_paginas_no_cargan_recursos_externos(paginas):
    """CA-06.2: ni hojas de estilo, ni scripts, ni fuentes, ni imágenes de otros dominios."""
    for ruta, html in paginas.items():
        assert "<link" not in html, ruta
        assert "<script src" not in html, ruta
        assert "@import" not in html and "url(" not in html, ruta
        assert not re.search(r'<img[^>]+src="https?:', html), ruta


# CA-06.3: contraste


@pytest.mark.parametrize(
    ("texto", "fondo"),
    [
        ("texto", "fondo"),
        ("texto", "superficie"),
        ("texto-suave", "fondo"),
        ("texto-suave", "superficie"),
        ("acento", "fondo"),
        ("acento", "superficie"),
        ("error", "fondo"),
        ("error", "superficie"),
        ("texto-boton", "acento"),
        ("texto-boton", "aviso"),
    ],
)
def test_ca_06_3_contraste_de_texto_aa(texto, fondo):
    """CA-06.3: cada par texto–fondo de base.html cumple 4,5:1 (WCAG 2.1 AA)."""
    colores = _variables_de_color()
    assert contraste(colores[texto], colores[fondo]) >= 4.5, (texto, fondo)


def test_ca_06_3_la_formula_de_contraste_es_la_de_wcag():
    """CA-06.3: blanco sobre negro da 21:1 y un color consigo mismo da 1:1."""
    assert contraste("#ffffff", "#000000") == pytest.approx(21)
    assert contraste("#5eb3ff", "#5eb3ff") == pytest.approx(1)


# CA-06.4: selector de fecha y hora


@pytest.mark.parametrize("ruta", ["/admin", "/admin/cortes/FUTURO"])
def test_ca_06_4_inicio_y_fin_llevan_el_selector_sobre_datetime_local(paginas, ruta):
    """CA-06.4: los campos siguen siendo datetime-local (CA-02.7) y el script los mejora."""
    html = paginas[ruta]
    for campo in ("inicio", "fin"):
        assert re.search(
            rf'<input type="datetime-local" name="{campo}"[^>]*data-selector-fecha-hora>', html
        ), (ruta, campo)
    assert 'querySelectorAll("input[data-selector-fecha-hora]")' in html


def test_ca_06_4_la_edicion_conserva_minutos_que_no_son_multiplo_de_5(paginas):
    """CA-06.4: el campo original trae la hora guardada; el script la respeta aunque sea 08:07."""
    html = paginas["/admin/cortes/FUTURO"]
    assert 'value="2026-12-10T08:07" data-selector-fecha-hora>' in html


# CA-06.6: comunas con barrios marcados


def test_ca_06_6_en_la_edicion_se_abre_la_comuna_con_barrios_marcados(paginas):
    """CA-06.6: el corte FUTURO tiene El Ingenio (comuna 17); solo esa comuna empieza abierta."""
    html = paginas["/admin/cortes/FUTURO"]
    abiertas = re.findall(r"<details open>\s*<summary>Comuna (\d+)</summary>", html)
    assert abiertas == ["17"]


def test_ca_06_6_sin_barrios_marcados_todas_las_comunas_cerradas(paginas):
    """CA-06.6: en el inicio y en el formulario nuevo no hay comunas abiertas."""
    for ruta in ("/", "/admin"):
        assert "<details open>" not in paginas[ruta], ruta
        assert '<div class="comunas">' in paginas[ruta], ruta
