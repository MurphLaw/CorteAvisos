"""CA-03.12, CA-03.14 y CA-03.15: configuración de la Lambda, clave de tokens, correo y ritmo."""

import boto3
import pytest
from moto import mock_aws

from app.clave import CLAVE_LOCAL as CLAVE_LOCAL_APP
from notificador.correo import CorreoLocal, CorreoSES, Ritmo
from notificador.dependencias import CLAVE_LOCAL, ErrorConfiguracion, desde_entorno

PARAM_CLAVE = "/avisacorte/clave-tokens"
CLAVE_PROD = "clave-de-prueba-para-prod"
COLA_PROD = "https://sqs.us-east-1.amazonaws.com/123456789012/avisacorte-avisos"
COLA_LOCAL = "http://localhost:9324/000000000000/avisacorte-avisos"

ENTORNO_PROD = {
    "APP_ENV": "prod",
    "AWS_REGION": "us-east-1",
    "COLA_AVISOS_URL": COLA_PROD,
    "URL_PUBLICA": "https://cortes.tu-dominio.com",
    "PARAM_CLAVE_TOKENS": PARAM_CLAVE,
    "REMITENTE": "avisos@cortes.tu-dominio.com",
}
ENTORNO_LOCAL = {
    "APP_ENV": "local",
    "DYNAMODB_ENDPOINT": "http://localhost:8000",
    "SQS_ENDPOINT": "http://localhost:9324",
    "COLA_AVISOS_URL": COLA_LOCAL,
}


class SSMQueCuenta:
    """Envuelve el cliente de SSM de moto y cuenta las lecturas."""

    def __init__(self, cliente):
        self.cliente = cliente
        self.lecturas = []

    def get_parameter(self, **kwargs):
        self.lecturas.append(kwargs)
        return self.cliente.get_parameter(**kwargs)


@pytest.fixture
def ssm():
    with mock_aws():
        cliente = boto3.client("ssm", region_name="us-east-1")
        cliente.put_parameter(Name=PARAM_CLAVE, Value=CLAVE_PROD, Type="SecureString")
        yield SSMQueCuenta(cliente)


# --- Clave de tokens (CA-03.14) ---


def test_ca_03_14_prod_lee_la_clave_de_ssm_una_vez_y_descifrada(ssm):
    """CA-03.14: en prod se lee el SecureString una sola vez, descifrado, y se usa tal cual."""
    deps = desde_entorno(ENTORNO_PROD, ssm=ssm)

    assert deps.clave == CLAVE_PROD.encode("utf-8")
    assert ssm.lecturas == [{"Name": PARAM_CLAVE, "WithDecryption": True}]


def test_ca_03_14_app_env_ausente_se_asume_prod(ssm):
    """CA-03.14 y 02-arquitectura.md: en la Lambda, si falta APP_ENV se asume prod."""
    entorno = {k: v for k, v in ENTORNO_PROD.items() if k != "APP_ENV"}

    deps = desde_entorno(entorno, ssm=ssm)

    assert deps.clave == CLAVE_PROD.encode("utf-8")


@pytest.mark.parametrize(
    "falta", ["PARAM_CLAVE_TOKENS", "REMITENTE", "COLA_AVISOS_URL", "URL_PUBLICA"]
)
def test_ca_03_14_prod_sin_variable_falla_nombrandola(ssm, falta):
    """CA-03.14: si falta una variable obligatoria en prod, el error la nombra."""
    entorno = {k: v for k, v in ENTORNO_PROD.items() if k != falta}

    with pytest.raises(ErrorConfiguracion, match=falta):
        desde_entorno(entorno, ssm=ssm)


def test_ca_03_14_prod_sin_parametro_en_ssm_falla_nombrandolo(ssm):
    """CA-03.14: si el parámetro no existe en SSM, la carga falla con su nombre."""
    entorno = ENTORNO_PROD | {"PARAM_CLAVE_TOKENS": "/avisacorte/no-existe"}

    with pytest.raises(ErrorConfiguracion, match="/avisacorte/no-existe"):
        desde_entorno(entorno, ssm=ssm)


def test_ca_03_14_local_usa_la_clave_fija_sin_leer_ssm(ssm):
    """CA-03.14: en local no se lee SSM y la clave es la misma clave fija de la app."""
    deps = desde_entorno(ENTORNO_LOCAL, ssm=ssm)

    assert deps.clave == CLAVE_LOCAL
    assert ssm.lecturas == []


def test_ca_03_14_clave_local_igual_a_la_de_la_app():
    """CA-03.14: la clave fija de la Lambda es la de app/clave.py, para que los enlaces
    de los correos de notificador-local funcionen en docker compose."""
    assert CLAVE_LOCAL == CLAVE_LOCAL_APP


# --- Correo (CA-03.15) ---


def test_ca_03_15_prod_usa_ses_con_remitente(ssm):
    """CA-03.15: en prod el adaptador de correo es SES, con REMITENTE."""
    deps = desde_entorno(ENTORNO_PROD, ssm=ssm)

    assert isinstance(deps.correo, CorreoSES)
    assert deps.correo.remitente == "avisos@cortes.tu-dominio.com"


def test_ca_03_15_local_usa_el_correo_por_log(ssm):
    """CA-03.15: en local (notificador-local) el adaptador escribe en el log."""
    assert isinstance(desde_entorno(ENTORNO_LOCAL, ssm=ssm).correo, CorreoLocal)


# --- Resto de la configuración ---


def test_prod_tablas_cola_y_url_publica(ssm):
    """Tablas con los nombres de la arquitectura por defecto, cola y URL pública del entorno."""
    deps = desde_entorno(ENTORNO_PROD | {"TABLA_CORTES": "otra-tabla"}, ssm=ssm)

    assert deps.tabla_barrios == "avisacorte-barrios"
    assert deps.tabla_suscripciones == "avisacorte-suscripciones"
    assert deps.tabla_cortes == "otra-tabla"
    assert deps.cola_url == COLA_PROD
    assert deps.url_publica == "https://cortes.tu-dominio.com"
    assert deps.dynamodb.meta.endpoint_url == "https://dynamodb.us-east-1.amazonaws.com"
    assert deps.sqs.meta.region_name == "us-east-1"


def test_local_usa_los_endpoints_locales_y_la_url_local(ssm):
    """En local, DynamoDB Local y ElasticMQ; URL_PUBLICA por defecto la de la app local."""
    deps = desde_entorno(ENTORNO_LOCAL, ssm=ssm)

    assert deps.dynamodb.meta.endpoint_url == "http://localhost:8000"
    assert deps.sqs.meta.endpoint_url == "http://localhost:9324"
    assert deps.url_publica == "http://localhost:8080"


def test_local_sin_cola_falla_nombrandola(ssm):
    entorno = {k: v for k, v in ENTORNO_LOCAL.items() if k != "COLA_AVISOS_URL"}

    with pytest.raises(ErrorConfiguracion, match="COLA_AVISOS_URL"):
        desde_entorno(entorno, ssm=ssm)


# --- Ritmo de envío (CA-03.12) ---


class Reloj:
    """Reloj monotónico falso: dormir avanza el tiempo."""

    def __init__(self):
        self.ahora = 100.0
        self.dormido = []

    def __call__(self):
        return self.ahora

    def dormir(self, segundos):
        self.dormido.append(segundos)
        self.ahora += segundos


def test_ca_03_12_un_correo_por_segundo():
    """CA-03.12: con 1 por segundo, el primero no espera y los siguientes esperan lo que falta."""
    reloj = Reloj()
    ritmo = Ritmo(1, reloj=reloj, dormir=reloj.dormir)

    ritmo.esperar_turno()
    reloj.ahora += 0.25  # el envío tarda 0,25 s
    ritmo.esperar_turno()
    ritmo.esperar_turno()

    assert reloj.dormido == [pytest.approx(0.75), pytest.approx(1.0)]


def test_ca_03_12_dos_por_segundo_espera_medio_segundo():
    reloj = Reloj()
    ritmo = Ritmo(2, reloj=reloj, dormir=reloj.dormir)

    ritmo.esperar_turno()
    ritmo.esperar_turno()

    assert reloj.dormido == [pytest.approx(0.5)]


def test_ca_03_12_si_ya_paso_el_intervalo_no_espera():
    """CA-03.12: entre invocaciones del mismo contenedor, si ya pasó el intervalo no se duerme."""
    reloj = Reloj()
    ritmo = Ritmo(1, reloj=reloj, dormir=reloj.dormir)

    ritmo.esperar_turno()
    reloj.ahora += 5
    ritmo.esperar_turno()

    assert reloj.dormido == []


def test_ca_03_12_correos_por_segundo_del_entorno(ssm):
    """CA-03.12: CORREOS_POR_SEGUNDO fija el ritmo; si falta, 1."""
    assert desde_entorno(ENTORNO_PROD, ssm=ssm).ritmo.intervalo == 1
    deps = desde_entorno(ENTORNO_PROD | {"CORREOS_POR_SEGUNDO": "4"}, ssm=ssm)
    assert deps.ritmo.intervalo == pytest.approx(0.25)


@pytest.mark.parametrize("valor", ["0", "-1", "abc", "", "nan", "inf"])
def test_ca_03_12_correos_por_segundo_invalido_falla_nombrandola(ssm, valor):
    """CA-03.12: un valor que no es un número finito mayor que 0 impide arrancar."""
    with pytest.raises(ErrorConfiguracion, match="CORREOS_POR_SEGUNDO"):
        desde_entorno(ENTORNO_PROD | {"CORREOS_POR_SEGUNDO": valor}, ssm=ssm)
