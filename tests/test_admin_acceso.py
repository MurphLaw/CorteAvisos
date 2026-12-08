"""Acceso a /admin: identidad del ALB, administrador simulado y Origin (F02-T06)."""

import base64
import json

import pytest
from starlette.requests import Request

from app.acceso import (
    ADMIN_LOCAL,
    OrigenNoPermitido,
    correo_del_encabezado,
    mismo_origen,
)

ENCABEZADO = "x-amzn-oidc-data"
URL_PUBLICA = "https://cortes.tu-dominio.com"
# Rutas de /admin que ya existen; T07 a T09 agregan las demás.
RUTAS_ADMIN = [
    ("get", "/admin"),
    ("post", "/admin/cortes"),
    ("get", "/admin/cortes/01JEXAMPLE"),
    ("post", "/admin/cortes/01JEXAMPLE"),
    ("post", "/admin/cortes/01JEXAMPLE/cancelar"),
]


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).decode().rstrip("=")


def jwt_del_alb(carga) -> str:
    """JWT con la forma del que pone el ALB. La firma no se verifica (decisión 5)."""
    cabecera = _b64(json.dumps({"alg": "ES256", "kid": "x", "signer": "arn:alb"}).encode())
    return f"{cabecera}.{_b64(json.dumps(carga).encode())}.firma-cualquiera"


# Lectura del encabezado


def test_ca_02_2_lee_el_correo_de_la_carga_del_jwt():
    """CA-02.2: creado_por toma el email de la carga, sin verificar la firma."""
    valor = jwt_del_alb({"sub": "123", "email": "sam@ejemplo.com", "exp": 1})
    assert correo_del_encabezado(valor) == "sam@ejemplo.com"


@pytest.mark.parametrize(
    "valor",
    [
        None,
        "",
        "sin-puntos",
        "dos.partes",
        "a.b.c.d",
        "cabecera.!!no-es-base64!!.firma",
        f"cabecera.{_b64(b'no es json')}.firma",
        f"cabecera.{_b64(bytes([0xFF, 0xFE]))}.firma",
        jwt_del_alb(["una", "lista"]),
        jwt_del_alb({"sub": "123"}),
        jwt_del_alb({"email": ""}),
        jwt_del_alb({"email": 42}),
    ],
)
def test_ca_02_1_encabezado_ilegible_da_none(valor):
    """CA-02.1: sin tres partes, carga que no es base64 ni JSON, o sin email → ilegible."""
    assert correo_del_encabezado(valor) is None


# Rutas en prod


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_ADMIN)
@pytest.mark.parametrize(
    "encabezados",
    [{}, {ENCABEZADO: "basura"}, {ENCABEZADO: jwt_del_alb({"sub": "sin-correo"})}],
)
def test_ca_02_1_en_prod_sin_identidad_del_alb_da_401(entorno, metodo, ruta, encabezados):
    """CA-02.1: en prod, sin encabezado o con uno ilegible, 401 y no se lee nada."""
    leidas = []
    entorno.app.state.cortes.de_los_meses = lambda meses: leidas.append(meses) or []

    respuesta = entorno.cliente.request(metodo, ruta, headers=encabezados)

    assert respuesta.status_code == 401
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "iniciar sesión" in respuesta.text
    assert leidas == []


def test_ca_02_1_en_prod_con_identidad_del_alb_entra(entorno):
    """CA-02.1: con el encabezado del ALB, /admin responde."""
    valor = jwt_del_alb({"email": "sam@ejemplo.com"})
    assert entorno.cliente.get("/admin", headers={ENCABEZADO: valor}).status_code == 200


def test_ca_02_1_en_local_no_exige_el_encabezado(entorno_local):
    """CA-02.1: en local, el administrador simulado entra sin encabezado."""
    assert entorno_local.cliente.get("/admin").status_code == 200


def test_ca_02_2_administrador_simulado_con_correo_fijo_de_desarrollo():
    """CA-02.2: en local, creado_por es un correo fijo que no es de nadie."""
    assert ADMIN_LOCAL == "admin@avisacorte.local"


def test_ca_02_1_el_401_no_deja_el_encabezado_en_el_log(entorno, caplog):
    """CA-02.1 y CA-02.14: el log del 401 no copia lo que llegó en el encabezado."""
    entorno.cliente.get("/admin", headers={ENCABEZADO: "valor-sospechoso"})
    assert "valor-sospechoso" not in caplog.text


# Origin (CA-02.13)


def peticion(app, metodo: str, origen: str | None) -> Request:
    encabezados = [] if origen is None else [(b"origin", origen.encode())]
    return Request({"type": "http", "method": metodo, "headers": encabezados, "app": app})


@pytest.mark.parametrize(
    "origen", ["https://otro-sitio.example", "null", "http://cortes.tu-dominio.com"]
)
def test_ca_02_13_post_con_otro_origen_da_403(entorno, origen):
    """CA-02.13: un POST con Origin distinto del de URL_PUBLICA (también null) se rechaza."""
    with pytest.raises(OrigenNoPermitido):
        mismo_origen(peticion(entorno.app, "POST", origen))


@pytest.mark.parametrize("origen", [URL_PUBLICA, f"{URL_PUBLICA}/", None])
def test_ca_02_13_post_del_mismo_origen_o_sin_origin_pasa(entorno, origen):
    """CA-02.13: el mismo origen de URL_PUBLICA, o sin Origin, sigue."""
    mismo_origen(peticion(entorno.app, "POST", origen))


def test_ca_02_13_get_no_se_revisa(entorno):
    """CA-02.13: solo los POST cambian datos; GET no se revisa."""
    mismo_origen(peticion(entorno.app, "GET", "https://otro-sitio.example"))


def test_ca_02_13_en_local_el_origen_es_el_de_url_publica_local(entorno_local):
    """CA-02.13: en local, URL_PUBLICA es http://localhost:8080."""
    mismo_origen(peticion(entorno_local.app, "POST", "http://localhost:8080"))
    with pytest.raises(OrigenNoPermitido):
        mismo_origen(peticion(entorno_local.app, "POST", "http://127.0.0.1:8080"))


def test_ca_02_13_las_paginas_de_admin_envian_el_referer_al_mismo_origen(entorno_local):
    """CA-02.13: con no-referrer los navegadores mandan Origin: null en los POST, así que
    /admin usa same-origin. Las páginas públicas siguen con no-referrer (CA-01.15)."""
    assert (
        '<meta name="referrer" content="same-origin">' in entorno_local.cliente.get("/admin").text
    )
    assert '<meta name="referrer" content="no-referrer">' in entorno_local.cliente.get("/").text


def test_ca_02_13_la_pagina_401_tambien_usa_same_origin(entorno):
    """CA-02.13: todas las páginas de /admin, también las de error."""
    assert 'content="same-origin"' in entorno.cliente.get("/admin").text


FORMULARIO = {
    "servicio": "agua",
    "barrios": ["el-ingenio"],
    "inicio": "2030-12-10T08:00",
    "fin": "2030-12-10T18:00",
    "descripcion": "Mantenimiento",
    "fuente_url": "",
}


@pytest.mark.parametrize(
    "ruta", ["/admin/cortes", "/admin/cortes/01JEXAMPLE", "/admin/cortes/01JEXAMPLE/cancelar"]
)
def test_ca_02_13_post_desde_otro_sitio_da_403_y_no_cambia_nada(entorno_local, ruta):
    """CA-02.13: la ruta rechaza el POST de otro origen antes de guardar o encolar."""
    respuesta = entorno_local.cliente.post(
        ruta, data=FORMULARIO, headers={"origin": "https://otro-sitio.example"}
    )

    assert respuesta.status_code == 403
    assert "rechazada" in respuesta.text
    assert entorno_local.dynamodb.scan(TableName="avisacorte-cortes")["Items"] == []
    assert entorno_local.mensajes() == []


def test_ca_02_13_post_desde_el_panel_pasa(entorno_local):
    """CA-02.13: el mismo origen de URL_PUBLICA (local: http://localhost:8080) registra."""
    respuesta = entorno_local.cliente.post(
        "/admin/cortes",
        data=FORMULARIO,
        headers={"origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert respuesta.status_code == 303
