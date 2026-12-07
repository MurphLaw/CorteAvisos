"""Logs sin correos completos ni tokens (F01, CA-01.15)."""

import logging
from datetime import UTC, datetime

import pytest
from uvicorn.logging import AccessFormatter

from app.logs import FiltroTokens, configurar_logs, enmascarar
from app.tokens import firmar_baja, firmar_confirmacion
from tests.conftest import ANA, CLAVE_PROD

CLAVE = CLAVE_PROD.encode("utf-8")


@pytest.fixture(autouse=True)
def log_de_acceso_limpio():
    """configurar_logs() agrega un filtro a uvicorn.access; cada prueba empieza sin él."""
    acceso = logging.getLogger("uvicorn.access")
    acceso.filters.clear()
    yield
    acceso.filters.clear()


@pytest.mark.parametrize(
    ("correo", "esperado"),
    [
        ("ana@ejemplo.com", "a***@ejemplo.com"),
        ("x@x.example", "x***@x.example"),
        ("sin-arroba", "***"),
        ("@ejemplo.com", "***"),
    ],
)
def test_ca_01_15_enmascarar(correo, esperado):
    """CA-01.15: primera letra, *** y el dominio, igual que en la Lambda."""
    assert enmascarar(correo) == esperado


def registro_de_acceso(ruta: str) -> logging.LogRecord:
    """Un registro con la forma exacta que emite uvicorn.access."""
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", ruta, "1.1", 200),
        None,
    )


@pytest.mark.parametrize("ruta", ["/confirmar?token={t}", "/baja?token={t}", "/baja?x=1&token={t}"])
def test_ca_01_15_filtro_tokens_borra_el_token_del_log_de_acceso(ruta):
    """CA-01.15: el log de acceso de uvicorn muestra token=*** en lugar del token."""
    token = firmar_baja(CLAVE, ANA)
    registro = registro_de_acceso(ruta.format(t=token))

    assert FiltroTokens().filter(registro) is True

    mensaje = registro.getMessage()
    assert token not in mensaje
    assert "token=***" in mensaje
    assert mensaje.endswith(" 200")


def test_ca_01_15_filtro_tokens_conserva_el_formato_de_uvicorn():
    """CA-01.15: tras el filtro, el formateador de uvicorn sigue funcionando."""
    token = firmar_confirmacion(CLAVE, ANA, ["el-ingenio"], datetime.now(UTC))
    registro = registro_de_acceso(f"/confirmar?token={token}")
    FiltroTokens().filter(registro)

    linea = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s').format(registro)

    assert linea.startswith('127.0.0.1:5000 - "GET /confirmar?token=*** HTTP/1.1" 200')


def test_ca_01_15_filtro_tokens_no_toca_otras_rutas():
    """CA-01.15: una ruta sin token queda igual."""
    registro = registro_de_acceso("/cortes?barrio=el-ingenio")
    FiltroTokens().filter(registro)

    assert "/cortes?barrio=el-ingenio" in registro.getMessage()


def test_ca_01_15_configurar_logs_instala_el_filtro_una_sola_vez():
    """CA-01.15: create_app() puede llamarse varias veces sin repetir el filtro."""
    configurar_logs()
    configurar_logs()

    filtros = logging.getLogger("uvicorn.access").filters
    assert [type(f) for f in filtros] == [FiltroTokens]


def test_ca_01_15_los_flujos_no_dejan_correos_ni_tokens_en_el_log(entorno, caplog):
    """CA-01.15: suscripción, error 503, confirmación, baja y enlace inválido no registran el
    correo completo ni el token; el correo aparece enmascarado."""
    caplog.set_level(logging.INFO)
    confirmar = firmar_confirmacion(CLAVE, ANA, ["el-ingenio"], datetime.now(UTC))
    baja = firmar_baja(CLAVE, ANA)

    entorno.cliente.post("/api/suscripciones", json={"email": ANA, "barrios": ["el-ingenio"]})
    entorno.cliente.get("/confirmar", params={"token": confirmar})
    entorno.cliente.get("/confirmar", params={"token": confirmar + "x"})
    entorno.cliente.get("/baja", params={"token": baja})
    entorno.sqs.delete_queue(QueueUrl=entorno.cola_url)
    entorno.cliente.post("/api/suscripciones", json={"email": ANA, "barrios": ["el-ingenio"]})

    # httpx es el cliente de las pruebas (TestClient), no la app: en prod no existe ese log.
    texto = " | ".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    assert "a***@ejemplo.com" in texto
    assert ANA not in texto
    assert confirmar not in texto
    assert baja not in texto
