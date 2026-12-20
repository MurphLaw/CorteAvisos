"""GET /confirmar y GET /baja (F01, CA-01.7 a CA-01.10)."""

import logging
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient

from app.main import create_app
from app.suscripciones import CONFIRMADA, PENDIENTE
from app.tokens import firmar_baja, firmar_confirmacion
from tests.conftest import ANA, CLAVE_PROD, settings_prod

CLAVE = CLAVE_PROD.encode("utf-8")
LUIS = "luis@ejemplo.com"
INVALIDO = "El enlace no es válido"
BARRIOS_DEL_CATALOGO = [
    "alameda",
    "el-ingenio",
    "san-fernando-viejo",
    "granada",
    "versalles",
    "el-lido",
]


def token_confirmacion(email, barrios, hace=timedelta(minutes=5), clave=CLAVE):
    return firmar_confirmacion(clave, email, barrios, datetime.now(UTC) - hace)


def estados(entorno) -> dict[tuple[str, str], str]:
    return {clave: s["estado"] for clave, s in entorno.suscripciones().items()}


def guardar(entorno, email, barrios):
    entorno.app.state.suscripciones.guardar_pendientes(email, barrios, datetime.now(UTC))


# CA-01.7


def test_ca_01_7_confirma_los_barrios_del_token_y_los_nombra(entorno):
    """CA-01.7: con un token vigente, pasan a confirmada las suscripciones del correo en los
    barrios del token, y la página de éxito nombra esos barrios."""
    guardar(entorno, ANA, ["el-ingenio", "alameda"])
    guardar(entorno, LUIS, ["el-ingenio"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"])}
    )

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "El Ingenio" in respuesta.text
    assert "Alameda" not in respuesta.text
    assert estados(entorno) == {
        ("el-ingenio", ANA): CONFIRMADA,
        ("alameda", ANA): PENDIENTE,
        ("el-ingenio", LUIS): PENDIENTE,
    }


def test_ca_01_7_abrir_el_enlace_otra_vez_da_el_mismo_resultado(entorno):
    """CA-01.7: el mismo enlace, abierto dos veces, responde igual."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = token_confirmacion(ANA, ["el-ingenio"])

    primera = entorno.cliente.get("/confirmar", params={"token": token})
    segunda = entorno.cliente.get("/confirmar", params={"token": token})

    assert (primera.status_code, primera.text) == (segunda.status_code, segunda.text)
    assert segunda.status_code == 200
    assert estados(entorno) == {("el-ingenio", ANA): CONFIRMADA}


def test_ca_01_7_vale_casi_48_horas_despues(entorno):
    """CA-01.7: un token emitido hace 47 h todavía confirma."""
    guardar(entorno, ANA, ["el-ingenio"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"], timedelta(hours=47))}
    )

    assert respuesta.status_code == 200


# CA-01.8


def test_ca_01_8_sin_suscripciones_da_404_y_no_crea_nada(entorno):
    """CA-01.8: si las suscripciones del token ya no existen, 404 y nada se crea."""
    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"])}
    )

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "suscríbete de nuevo" in respuesta.text.lower()
    assert entorno.suscripciones() == {}


def test_ca_01_8_confirma_las_que_existen_e_ignora_las_demas(entorno):
    """CA-01.8: con solo algunas existentes, confirma esas, no crea las otras y nombra solo
    las confirmadas."""
    guardar(entorno, ANA, ["alameda"])

    respuesta = entorno.cliente.get(
        "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio", "alameda"])}
    )

    assert respuesta.status_code == 200
    assert "Alameda" in respuesta.text
    assert "El Ingenio" not in respuesta.text
    assert estados(entorno) == {("alameda", ANA): CONFIRMADA}


def test_ca_01_8_despues_de_una_baja_el_enlace_de_confirmacion_no_recrea(entorno):
    """CA-01.8: confirmar después de darse de baja no vuelve a suscribir."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = token_confirmacion(ANA, ["el-ingenio"])
    entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, ANA)})

    respuesta = entorno.cliente.get("/confirmar", params={"token": token})

    assert respuesta.status_code == 404
    assert entorno.suscripciones() == {}


# CA-01.9


def test_ca_01_9_borra_todas_las_del_correo_en_cualquier_estado(entorno):
    """CA-01.9: la baja elimina todas las suscripciones del correo y solo esas."""
    guardar(entorno, ANA, ["el-ingenio", "alameda", "granada"])
    entorno.app.state.suscripciones.confirmar(ANA, ["el-ingenio"])
    guardar(entorno, LUIS, ["el-ingenio"])

    respuesta = entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, ANA)})

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "Te diste de baja" in respuesta.text
    assert estados(entorno) == {("el-ingenio", LUIS): PENDIENTE}


def test_ca_01_9_repetir_la_baja_o_sin_suscripciones_da_la_misma_pagina(entorno):
    """CA-01.9: abrir la baja otra vez, o con un correo sin suscripciones, da la misma página."""
    guardar(entorno, ANA, ["el-ingenio"])
    token = firmar_baja(CLAVE, ANA)

    primera = entorno.cliente.get("/baja", params={"token": token})
    segunda = entorno.cliente.get("/baja", params={"token": token})
    sin_nada = entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, LUIS)})

    assert primera.status_code == segunda.status_code == sin_nada.status_code == 200
    assert primera.text == segunda.text == sin_nada.text


# CA-01.10


def casos_invalidos():
    otra = b"otra-clave"
    return [
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"], timedelta(hours=48))),
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"]) + "x"),
        ("/confirmar", firmar_baja(CLAVE, ANA)),
        ("/confirmar", token_confirmacion(ANA, ["el-ingenio"], clave=otra)),
        ("/confirmar", "no-es-un-token"),
        ("/confirmar", ""),
        ("/confirmar", None),
        ("/baja", token_confirmacion(ANA, ["el-ingenio"])),
        ("/baja", firmar_baja(otra, ANA)),
        ("/baja", firmar_baja(CLAVE, ANA)[:-2]),
        ("/baja", ""),
        ("/baja", None),
    ]


IDS = [
    "confirmar-vencido",
    "confirmar-alterado",
    "confirmar-con-token-de-baja",
    "confirmar-otra-clave",
    "confirmar-malformado",
    "confirmar-vacio",
    "confirmar-sin-token",
    "baja-con-token-de-confirmacion",
    "baja-otra-clave",
    "baja-recortado",
    "baja-vacio",
    "baja-sin-token",
]


@pytest.mark.parametrize("indice", range(len(IDS)), ids=IDS)
def test_ca_01_10_enlace_invalido_da_400_y_no_cambia_nada(entorno, indice):
    """CA-01.10: token alterado, vencido, de otro propósito, de otra clave o ausente: 400 con
    la página de enlace inválido, y las suscripciones no cambian."""
    ruta, token = casos_invalidos()[indice]
    guardar(entorno, ANA, ["el-ingenio", "alameda"])
    antes = entorno.suscripciones()

    respuesta = entorno.cliente.get(ruta, params={} if token is None else {"token": token})

    assert respuesta.status_code == 400
    assert respuesta.headers["content-type"].startswith("text/html")
    assert INVALIDO in respuesta.text
    assert entorno.suscripciones() == antes


# CA-01.13 y CA-01.14: GET /


class Formulario(HTMLParser):
    """Recoge los controles del HTML: inputs (tipo, nombre, valor), textarea y select."""

    def __init__(self):
        super().__init__()
        self.inputs, self.otros = [], []

    def handle_starttag(self, etiqueta, atributos):
        atributos = dict(atributos)
        if etiqueta == "input":
            self.inputs.append(atributos)
        elif etiqueta in ("textarea", "select"):
            self.otros.append(etiqueta)


def controles(html: str) -> Formulario:
    formulario = Formulario()
    formulario.feed(html)
    return formulario


def test_ca_01_13_inicio_muestra_el_formulario_con_todos_los_barrios(entorno):
    """CA-01.13: GET / da 200 en HTML con un campo de correo y una casilla por barrio."""
    respuesta = entorno.cliente.get("/")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert '<html lang="es">' in respuesta.text
    casillas = [i for i in controles(respuesta.text).inputs if i.get("type") == "checkbox"]
    assert {c["name"] for c in casillas} == {"barrios"}
    assert sorted(c["value"] for c in casillas) == sorted(BARRIOS_DEL_CATALOGO)


def solo_el_formulario_de_suscripcion(html: str) -> str:
    inicio = html.index('<form id="suscripcion">')
    return html[inicio : html.index("</form>", inicio)]


def test_ca_01_13_el_unico_texto_libre_es_el_correo(entorno):
    """CA-01.13: el formulario no tiene campo de texto libre para barrios: el único texto es el
    correo. Se revisa solo el formulario: la portada tiene también el selector de barrio de la
    consulta pública (F04, CA-04.8), que no es texto libre."""
    formulario = controles(solo_el_formulario_de_suscripcion(entorno.cliente.get("/").text))

    de_texto = [i for i in formulario.inputs if i.get("type") not in ("checkbox", "submit")]
    assert len(de_texto) == 1
    correo = de_texto[0]
    assert (correo["type"], correo["name"], correo.get("maxlength")) == ("email", "email", "254")
    assert formulario.otros == []


def test_ca_01_13_agrupa_por_comuna_en_orden_y_por_nombre(entorno):
    """CA-01.13: comunas en orden numérico, barrios por nombre dentro de cada una. Se revisa solo
    el formulario: el selector de F04 (CA-04.8) repite las comunas y los barrios."""
    html = solo_el_formulario_de_suscripcion(entorno.cliente.get("/").text)

    posiciones = [
        html.index(texto)
        for texto in [
            "Comuna 2",
            "Granada",
            "Versalles",
            "Comuna 9",
            "Alameda",
            "Comuna 17",
            "El Ingenio",
            "Comuna 19",
            "El Lido",
            "San Fernando Viejo",
        ]
    ]
    assert posiciones == sorted(posiciones)


def test_ca_01_13_el_formulario_llama_a_la_api_y_muestra_el_mensaje(entorno):
    """CA-01.13: al enviar, la página hace fetch a POST /api/suscripciones con JSON y muestra
    el mensaje de la respuesta."""
    html = entorno.cliente.get("/").text

    assert 'fetch("/api/suscripciones"' in html
    assert '"Content-Type": "application/json"' in html
    assert "datos.mensaje" in html
    assert 'id="resultado"' in html


def test_ca_01_13_el_pie_cita_la_fuente_del_catalogo(entorno):
    """CA-01.13 (datos/README.md): el pie cita el Divipola de Planeación Municipal."""
    html = entorno.cliente.get("/").text

    assert "Departamento Administrativo de Planeación Municipal" in html
    assert "datos-divipola-idesc" in html


def test_ca_01_14_inicio_y_suscripciones_leen_el_catalogo_una_vez(entorno):
    """CA-01.14: varias visitas a GET / y una suscripción hacen un solo Scan del catálogo."""
    scans = []
    entorno.app.state.dynamodb.meta.events.register(
        "before-call.dynamodb.Scan", lambda **kwargs: scans.append(1)
    )

    for _ in range(5):
        assert entorno.cliente.get("/").status_code == 200
    entorno.cliente.post("/api/suscripciones", json={"email": ANA, "barrios": ["el-ingenio"]})

    assert len(scans) == 1


# CA-01.13: horas del recordatorio


@pytest.mark.parametrize(("horas", "texto"), [(12, "12 horas antes"), (1, "1 hora antes")])
def test_ca_01_13_la_portada_usa_las_horas_configuradas(entorno, horas, texto):
    """CA-01.13 (apoyo): la portada dice las horas de HORAS_RECORDATORIO, que se bajan para la
    demo, en lugar de un 12 fijo."""
    app = create_app(settings_prod(cola_avisos_url=entorno.cola_url, horas_recordatorio=horas))

    assert texto in TestClient(app).get("/").text


# CA-01.15: Referer


def test_ca_01_15_las_paginas_no_envian_el_referer(entorno):
    """CA-01.15: las páginas piden no enviar el Referer, para que el token de la URL no salga
    hacia los enlaces externos (el pie enlaza a cali.gov.co)."""
    guardar(entorno, ANA, ["el-ingenio"])
    respuestas = [
        entorno.cliente.get("/"),
        entorno.cliente.get(
            "/confirmar", params={"token": token_confirmacion(ANA, ["el-ingenio"])}
        ),
        entorno.cliente.get("/confirmar", params={"token": "no-es-un-token"}),
        entorno.cliente.get("/baja", params={"token": firmar_baja(CLAVE, ANA)}),
    ]

    for respuesta in respuestas:
        assert '<meta name="referrer" content="no-referrer">' in respuesta.text


# CA-01.17: errores de DynamoDB en las páginas


NO_DISPONIBLE = "Intenta de nuevo en unos minutos"


def test_ca_01_17_inicio_sin_catalogo_da_503_en_espanol(entorno, caplog):
    """CA-01.17: si falla DynamoDB en GET /, 503 con la página en español y el error en el log."""
    entorno.dynamodb.delete_table(TableName="avisacorte-barrios")
    caplog.set_level(logging.INFO)

    respuesta = entorno.cliente.get("/")

    assert respuesta.status_code == 503
    assert respuesta.headers["content-type"].startswith("text/html")
    assert NO_DISPONIBLE in respuesta.text
    errores = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert errores and "Scan" in errores[0]


@pytest.mark.parametrize(("ruta", "operacion"), [("/confirmar", "UpdateItem"), ("/baja", "Query")])
def test_ca_01_17_confirmar_y_baja_sin_tabla_dan_503_sin_correo_ni_token(
    entorno, caplog, ruta, operacion
):
    """CA-01.17: si falla DynamoDB con un token válido, 503 en español; el error queda en el log
    sin el correo completo ni el token."""
    if ruta == "/confirmar":
        token = token_confirmacion(ANA, ["el-ingenio"])
    else:
        token = firmar_baja(CLAVE, ANA)
    entorno.dynamodb.delete_table(TableName="avisacorte-suscripciones")
    caplog.set_level(logging.INFO)

    respuesta = entorno.cliente.get(ruta, params={"token": token})

    assert respuesta.status_code == 503
    assert NO_DISPONIBLE in respuesta.text
    texto = " | ".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    errores = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert errores and operacion in errores[0]
    assert ANA not in texto
    assert token not in texto


@pytest.mark.parametrize(
    ("ruta", "metodo"),
    [
        ("/", "catalogo.por_comuna"),
        ("/confirmar", "suscripciones.confirmar"),
        ("/baja", "suscripciones.dar_de_baja"),
    ],
)
def test_ca_01_17_sin_conexion_a_dynamodb_da_503(entorno, monkeypatch, caplog, ruta, metodo):
    """CA-01.17: también si DynamoDB no responde (BotoCoreError, el fallo típico en Fargate)."""
    objeto, nombre = metodo.split(".")

    def sin_conexion(*args, **kwargs):
        raise EndpointConnectionError(endpoint_url="https://dynamodb.us-east-1.amazonaws.com")

    monkeypatch.setattr(getattr(entorno.app.state, objeto), nombre, sin_conexion)
    caplog.set_level(logging.INFO)
    if ruta == "/confirmar":
        params = {"token": token_confirmacion(ANA, ["el-ingenio"])}
    elif ruta == "/baja":
        params = {"token": firmar_baja(CLAVE, ANA)}
    else:
        params = {}

    respuesta = entorno.cliente.get(ruta, params=params)

    assert respuesta.status_code == 503
    assert NO_DISPONIBLE in respuesta.text
    errores = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert errores and "EndpointConnectionError" in errores[0]


def test_ca_01_17_la_pagina_503_es_solo_de_las_paginas_publicas(entorno):
    """CA-01.17: el 503 en HTML vale para GET /, /confirmar y /baja. Otra ruta que deje escapar
    un error de AWS (por ejemplo, de /admin en F02) no recibe esa página pública."""

    @entorno.app.get("/otra-ruta")
    def otra_ruta():
        raise ClientError({"Error": {"Code": "Boom"}}, "CreateSchedule")

    respuesta = TestClient(entorno.app, raise_server_exceptions=False).get("/otra-ruta")

    assert respuesta.status_code == 500
    assert NO_DISPONIBLE not in respuesta.text
