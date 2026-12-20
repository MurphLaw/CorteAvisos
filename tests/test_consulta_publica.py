"""Consulta pública de cortes: GET / y GET /cortes (F04)."""

import logging
import re
from datetime import UTC, datetime
from html.parser import HTMLParser

import pytest
from botocore.exceptions import EndpointConnectionError

from app.cortes import (
    CANCELADO,
    PROGRAMADO,
    TEXTO_SERVICIO,
    Corte,
    Cortes,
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


# GET /: lista de próximos cortes


class Espia:
    """Envuelve el cliente de DynamoDB de Cortes y registra cada operación con sus parámetros."""

    def __init__(self, cliente):
        self._cliente = cliente
        self.operaciones = []
        self.exceptions = cliente.exceptions

    def __getattr__(self, nombre):
        metodo = getattr(self._cliente, nombre)

        def registrar(**kwargs):
            self.operaciones.append((nombre, kwargs))
            return metodo(**kwargs)

        return registrar


@pytest.fixture
def publico(entorno):
    """App en prod contra moto, con el reloj fijo en AHORA y un repositorio para sembrar cortes."""
    entorno.app.state.reloj = lambda: AHORA
    entorno.cortes = Cortes(entorno.dynamodb, TABLA_CORTES)
    return entorno


def sembrar(entorno, *cortes):
    for c in cortes:
        entorno.cortes.crear(c)


def tarjeta(html: str, corte_id: str) -> str:
    """El HTML de un corte de la lista, o "" si no aparece."""
    encontrado = re.search(
        rf'<article class="corte" id="corte-{corte_id}">(.*?)</article>', html, re.DOTALL
    )
    return encontrado.group(1) if encontrado else ""


def test_ca_04_1_inicio_lista_los_proximos_por_inicio(publico):
    """CA-04.1: GET / lista los próximos cortes por inicio, con servicio, nombres de los barrios
    e inicio y fin en hora de Colombia."""
    sembrar(
        publico,
        corte(
            "B1",
            servicio="energia",
            barrios=["granada"],
            inicio="2026-12-12T14:00:00Z",
            fin="2026-12-12T20:30:00Z",
        ),
        corte("A1"),
    )

    html = publico.cliente.get("/").text

    assert html.index('id="corte-A1"') < html.index('id="corte-B1"')
    agua, energia = tarjeta(html, "A1"), tarjeta(html, "B1")
    assert "agua" in agua
    assert "El Ingenio, San Fernando Viejo" in agua
    assert "10 de diciembre de 2026, 8:00 a. m." in agua
    assert "10 de diciembre de 2026, 6:00 p. m." in agua
    assert "energía" in energia
    assert "Granada" in energia
    assert "12 de diciembre de 2026, 9:00 a. m." in energia
    assert "12 de diciembre de 2026, 3:30 p. m." in energia


def test_ca_04_1_la_lista_va_despues_del_formulario(publico):
    """CA-04.1: la sección de cortes va después del formulario de suscripción (plan de F04)."""
    sembrar(publico, corte("A1"))

    html = publico.cliente.get("/").text

    assert html.index('<form id="suscripcion">') < html.index("Próximos cortes")
    assert html.index("Próximos cortes") < html.index('id="corte-A1"')


def test_ca_04_1_marca_en_curso(publico):
    """CA-04.1: un corte que ya empezó y no ha terminado aparece marcado "En curso"."""
    sembrar(
        publico,
        corte("C1", inicio="2026-12-07T13:00:00Z", fin="2026-12-07T20:00:00Z"),
        corte("A1"),
    )

    html = publico.cliente.get("/").text

    assert "En curso" in tarjeta(html, "C1")
    assert "En curso" not in tarjeta(html, "A1")


def test_ca_04_1_no_muestra_cancelados_ni_terminados(publico):
    """CA-04.1: los cortes cancelados y los que ya terminaron no aparecen."""
    sembrar(
        publico,
        corte("D1", estado=CANCELADO),
        corte("E1", inicio="2026-12-06T13:00:00Z", fin="2026-12-06T20:00:00Z"),
        corte("A1"),
    )

    html = publico.cliente.get("/").text

    assert tarjeta(html, "A1")
    assert 'id="corte-D1"' not in html
    assert 'id="corte-E1"' not in html


def test_ca_04_1_corte_que_cruza_el_mes_sigue_en_la_lista(publico):
    """CA-04.1 y la ventana de "Reglas": un corte que empezó el mes anterior y aún no termina
    aparece (en curso). No aparecen los que empezaron antes del mes anterior ni los que
    empiezan después del mes siguiente."""
    sembrar(
        publico,
        corte("G1", inicio="2026-11-30T13:00:00Z", fin="2026-12-08T13:00:00Z", mes="2026-11"),
        corte("H1", inicio="2026-10-30T13:00:00Z", fin="2026-12-30T13:00:00Z", mes="2026-10"),
        corte("J1", inicio="2027-02-01T13:00:00Z", fin="2027-02-01T20:00:00Z", mes="2027-02"),
    )

    html = publico.cliente.get("/").text

    assert "En curso" in tarjeta(html, "G1")
    assert 'id="corte-H1"' not in html
    assert 'id="corte-J1"' not in html


def test_ca_04_2_sin_cortes_lo_dice_y_mantiene_el_formulario(publico):
    """CA-04.2: sin cortes por mostrar, la página lo dice y el formulario de suscripción sigue."""
    sembrar(publico, corte("D1", estado=CANCELADO))

    respuesta = publico.cliente.get("/")

    assert respuesta.status_code == 200
    assert "No hay cortes programados" in respuesta.text
    assert '<form id="suscripcion">' in respuesta.text
    assert 'class="corte"' not in respuesta.text


@pytest.mark.parametrize(
    ("ruta", "params"),
    [("/", {}), ("/cortes", {"barrio": "el-ingenio"})],
    ids=["inicio", "cortes"],
)
def test_ca_04_4_inicio_y_cortes_solo_consultan_por_mes(publico, ruta, params):
    """CA-04.4: las listas de / y de /cortes salen de una Query al índice por-mes por cada mes
    de la ventana, nunca de un Scan de avisacorte-cortes."""
    espia = Espia(publico.dynamodb)
    publico.app.state.cortes = Cortes(espia, TABLA_CORTES)

    assert publico.cliente.get(ruta, params=params).status_code == 200

    assert [nombre for nombre, _ in espia.operaciones] == ["query"] * 3
    assert {p["IndexName"] for _, p in espia.operaciones} == {"por-mes"}
    assert [p["ExpressionAttributeValues"][":mes"]["S"] for _, p in espia.operaciones] == [
        "2026-11",
        "2026-12",
        "2027-01",
    ]


def test_ca_04_10_muestra_descripcion_y_fuente(publico):
    """CA-04.10: cada corte muestra su descripción y, si tiene fuente, un enlace que abre en otra
    pestaña sin pasar el referrer."""
    sembrar(
        publico,
        corte(
            "A1",
            descripcion="Mantenimiento de la red de acueducto",
            fuente_url="https://ejemplo.com/anuncio?id=7",
        ),
    )

    tarjeta_a1 = tarjeta(publico.cliente.get("/").text, "A1")

    assert "Mantenimiento de la red de acueducto" in tarjeta_a1
    enlace = re.search(r"<a ([^>]*)>Ver anuncio original</a>", tarjeta_a1)
    assert enlace
    assert 'href="https://ejemplo.com/anuncio?id=7"' in enlace.group(1)
    assert 'target="_blank"' in enlace.group(1)
    assert 'rel="noopener noreferrer"' in enlace.group(1)


def test_ca_04_10_sin_fuente_no_hay_enlace(publico):
    """CA-04.10: sin fuente_url no hay enlace al anuncio."""
    sembrar(publico, corte("A1"))

    tarjeta_a1 = tarjeta(publico.cliente.get("/").text, "A1")

    assert "Corte A1" in tarjeta_a1
    assert "Ver anuncio original" not in tarjeta_a1


def test_ca_04_10_la_descripcion_se_escapa(publico):
    """CA-04.10: la descripción la escribe un administrador, pero se muestra escapada."""
    sembrar(publico, corte("A1", descripcion='<script>alert("hola")</script>'))

    html = publico.cliente.get("/").text

    assert "&lt;script&gt;" in tarjeta(html, "A1")
    assert '<script>alert("hola")' not in html


# GET /cortes?barrio=…


def test_ca_04_5_filtra_por_barrio_y_lo_nombra(publico):
    """CA-04.5: con un barrio del catálogo, la página lo nombra y lista solo sus próximos cortes,
    con las mismas reglas y el mismo formato de CA-04.1: por inicio, "En curso", sin cancelados
    ni terminados."""
    sembrar(
        publico,
        corte("A1"),
        corte("C1", inicio="2026-12-07T13:00:00Z", fin="2026-12-07T20:00:00Z"),
        corte("A2", barrios=["granada"]),
        corte("D1", estado=CANCELADO),
        corte("E1", inicio="2026-12-06T13:00:00Z", fin="2026-12-06T20:00:00Z"),
    )

    respuesta = publico.cliente.get("/cortes", params={"barrio": "el-ingenio"})

    assert respuesta.status_code == 200
    html = respuesta.text
    assert "<h1>Próximos cortes en El Ingenio</h1>" in html
    assert html.index('id="corte-C1"') < html.index('id="corte-A1"')
    assert "En curso" in tarjeta(html, "C1")
    agua = tarjeta(html, "A1")
    assert "En curso" not in agua
    assert "El Ingenio, San Fernando Viejo" in agua
    assert "10 de diciembre de 2026, 8:00 a. m." in agua
    for ausente in ("A2", "D1", "E1"):
        assert f'id="corte-{ausente}"' not in html


def test_ca_04_5_barrio_sin_cortes_lo_dice(publico):
    """CA-04.5: si el barrio no tiene próximos cortes, la página lo dice con su nombre."""
    sembrar(publico, corte("A1"))

    respuesta = publico.cliente.get("/cortes", params={"barrio": "versalles"})

    assert respuesta.status_code == 200
    assert "No hay cortes programados en Versalles" in respuesta.text
    assert 'class="corte"' not in respuesta.text


@pytest.mark.parametrize(
    "barrio",
    ["no-existe", "x" * 3000, "<script>alert(1)</script>"],
    ids=["slug", "muy-largo", "html"],
)
def test_ca_04_6_barrio_desconocido_da_aviso_sin_consultar(publico, barrio):
    """CA-04.6: un barrio que no está en el catálogo da 200 con el aviso, sin consultar
    DynamoDB y sin repetir el valor recibido en el HTML."""
    sembrar(publico, corte("A1"))
    espia = Espia(publico.dynamodb)
    publico.app.state.cortes = Cortes(espia, TABLA_CORTES)

    respuesta = publico.cliente.get("/cortes", params={"barrio": barrio})

    assert respuesta.status_code == 200
    assert "No encontramos ese barrio" in respuesta.text
    assert 'class="corte"' not in respuesta.text
    assert espia.operaciones == []
    assert barrio not in respuesta.text
    assert "alert(1)" not in respuesta.text


@pytest.mark.parametrize("ruta", ["/cortes", "/cortes?barrio="], ids=["sin-barrio", "vacio"])
def test_ca_04_7_sin_barrio_redirige_a_inicio(publico, ruta):
    """CA-04.7: sin barrio, o con barrio vacío, 303 a la portada, que ya tiene la lista completa."""
    respuesta = publico.cliente.get(ruta, follow_redirects=False)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/"


def test_f04_paginas_publicas_usan_no_referrer(publico):
    """Reglas de F04 (02-arquitectura.md): las páginas públicas usan no-referrer."""
    html = publico.cliente.get("/cortes", params={"barrio": "el-ingenio"}).text

    assert '<meta name="referrer" content="no-referrer">' in html


# CA-04.8: selector de barrio


class Selector(HTMLParser):
    """Lee el formulario que apunta a /cortes: sus atributos, grupos, opciones y botón, y los
    enlaces de la página."""

    def __init__(self):
        super().__init__()
        self.formulario = None
        self.dentro = False
        self.selects = []
        self.grupos = []
        self.opciones = []  # (value, texto, selected)
        self.botones = []
        self.enlaces = []  # (href, texto)
        self._opcion = None
        self._enlace = None

    def handle_starttag(self, etiqueta, atributos):
        atributos = dict(atributos)
        if etiqueta == "form" and atributos.get("action") == "/cortes":
            self.formulario, self.dentro = atributos, True
        elif etiqueta == "a":
            self._enlace = [atributos.get("href"), ""]
        elif not self.dentro:
            return
        elif etiqueta == "select":
            self.selects.append(atributos.get("name"))
        elif etiqueta == "optgroup":
            self.grupos.append(atributos.get("label"))
        elif etiqueta == "option":
            self._opcion = [atributos.get("value"), "", "selected" in atributos]
        elif etiqueta == "button":
            self.botones.append(atributos.get("type"))

    def handle_data(self, texto):
        if self._opcion is not None:
            self._opcion[1] += texto
        if self._enlace is not None:
            self._enlace[1] += texto

    def handle_endtag(self, etiqueta):
        if etiqueta == "form":
            self.dentro = False
        elif etiqueta == "option" and self._opcion is not None:
            self.opciones.append((self._opcion[0], self._opcion[1].strip(), self._opcion[2]))
            self._opcion = None
        elif etiqueta == "a" and self._enlace is not None:
            self.enlaces.append((self._enlace[0], self._enlace[1].strip()))
            self._enlace = None


def selector(html: str) -> Selector:
    leido = Selector()
    leido.feed(html)
    return leido


# Catálogo de prueba (tests/conftest.py) por comuna y, dentro, por nombre.
OPCIONES_POR_COMUNA = [
    "",
    "granada",
    "versalles",
    "alameda",
    "el-ingenio",
    "el-lido",
    "san-fernando-viejo",
]


def test_ca_04_8_inicio_tiene_selector_por_comuna(publico):
    """CA-04.8: GET / tiene un formulario GET a /cortes con <select name="barrio">, una opción
    vacía y todos los barrios del catálogo agrupados por comuna, sin depender de JavaScript."""
    leido = selector(publico.cliente.get("/").text)

    assert leido.formulario is not None
    assert leido.formulario.get("method", "").lower() == "get"
    assert leido.selects == ["barrio"]
    assert leido.grupos == ["Comuna 2", "Comuna 9", "Comuna 17", "Comuna 19"]
    assert [valor for valor, _, _ in leido.opciones] == OPCIONES_POR_COMUNA
    assert leido.opciones[0][1] == "Elige un barrio"
    assert not any(elegida for _, _, elegida in leido.opciones)
    # Sin JavaScript: el formulario se envía con su botón.
    assert leido.botones == ["submit"]


def test_ca_04_8_cortes_marca_el_barrio_y_enlaza_a_inicio(publico):
    """CA-04.8: GET /cortes muestra el mismo selector con el barrio actual elegido y un enlace
    de vuelta a la portada."""
    leido = selector(publico.cliente.get("/cortes", params={"barrio": "el-ingenio"}).text)

    assert leido.selects == ["barrio"]
    assert [valor for valor, _, _ in leido.opciones] == OPCIONES_POR_COMUNA
    assert [valor for valor, _, elegida in leido.opciones if elegida] == ["el-ingenio"]
    assert ("/", "Ver todos los cortes") in leido.enlaces


def test_ca_04_8_barrio_desconocido_tambien_tiene_selector(publico):
    """CA-04.8 con CA-04.6: si el barrio no existe, la página ofrece el selector (sin nada
    elegido) y el enlace a la portada."""
    leido = selector(publico.cliente.get("/cortes", params={"barrio": "no-existe"}).text)

    assert [valor for valor, _, _ in leido.opciones] == OPCIONES_POR_COMUNA
    assert not any(elegida for _, _, elegida in leido.opciones)
    assert ("/", "Ver todos los cortes") in leido.enlaces


# CA-04.9: 503 si falla DynamoDB

NO_DISPONIBLE = "Intenta de nuevo en unos minutos"  # Página de 503 de F01 (CA-01.17).
RUTAS_PUBLICAS = [("/", {}), ("/cortes", {"barrio": "el-ingenio"})]


def errores_del_log(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]


@pytest.mark.parametrize(("ruta", "params"), RUTAS_PUBLICAS, ids=["inicio", "cortes"])
def test_ca_04_9_sin_tabla_de_cortes_da_503(publico, caplog, ruta, params):
    """CA-04.9: si falla la lectura de cortes, 503 con la página de F01, y el log registra la
    ruta y el error, pero no la query string."""
    publico.dynamodb.delete_table(TableName=TABLA_CORTES)
    caplog.set_level(logging.INFO)

    respuesta = publico.cliente.get(ruta, params=params)

    assert respuesta.status_code == 503
    assert respuesta.headers["content-type"].startswith("text/html")
    assert NO_DISPONIBLE in respuesta.text
    errores = errores_del_log(caplog)
    assert errores and ruta in errores[0] and "Query" in errores[0]
    # httpx es el cliente de las pruebas, no la app (igual que en CA-01.17).
    de_la_app = " ".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    assert "barrio=" not in de_la_app


@pytest.mark.parametrize(("ruta", "params"), RUTAS_PUBLICAS, ids=["inicio", "cortes"])
def test_ca_04_9_sin_conexion_a_dynamodb_da_503(publico, monkeypatch, caplog, ruta, params):
    """CA-04.9: también si DynamoDB no responde (BotoCoreError, el fallo típico en Fargate)."""

    def sin_conexion(*args, **kwargs):
        raise EndpointConnectionError(endpoint_url="https://dynamodb.us-east-1.amazonaws.com")

    monkeypatch.setattr(publico.app.state.cortes, "de_los_meses", sin_conexion)
    caplog.set_level(logging.INFO)

    respuesta = publico.cliente.get(ruta, params=params)

    assert respuesta.status_code == 503
    assert NO_DISPONIBLE in respuesta.text
    errores = errores_del_log(caplog)
    assert errores and ruta in errores[0] and "EndpointConnectionError" in errores[0]
    de_la_app = " ".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    assert "barrio=" not in de_la_app
