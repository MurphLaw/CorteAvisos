"""Panel de cortes /admin (F02), en local con el administrador simulado y moto."""

import base64
import json
import logging
import re
from datetime import UTC, datetime

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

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


# CA-02.4 a CA-02.6: registro (POST /admin/cortes)

FORMULARIO = {
    "servicio": "agua",
    "barrios": ["el-ingenio", "san-fernando-viejo", "el-ingenio"],
    "inicio": "2026-12-10T08:00",
    "fin": "2026-12-10T18:00",
    "descripcion": "Mantenimiento de redes",
    "fuente_url": "",
}


def cortes_guardados(entorno) -> list[Corte]:
    items = entorno.dynamodb.scan(TableName=TABLA_CORTES)["Items"]
    return [Cortes(entorno.dynamodb, TABLA_CORTES).obtener(i["corte_id"]["S"]) for i in items]


def test_ca_02_4_registra_el_corte_encola_el_aviso_y_redirige(admin):
    """CA-02.4: corte guardado con todos sus campos, un único aviso y 303 a /admin."""
    respuesta = admin.cliente.post("/admin/cortes", data=FORMULARIO, follow_redirects=False)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin"
    [guardado] = cortes_guardados(admin)
    assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", guardado.corte_id)
    assert guardado == Corte(
        corte_id=guardado.corte_id,
        servicio="agua",
        barrios=["el-ingenio", "san-fernando-viejo"],
        inicio="2026-12-10T13:00:00Z",
        fin="2026-12-10T23:00:00Z",
        descripcion="Mantenimiento de redes",
        estado=PROGRAMADO,
        creado_por="admin@avisacorte.local",
        mes="2026-12",
        fuente_url=None,
        horario=f"avisacorte-recordatorio-{guardado.corte_id}",
    )
    assert admin.mensajes() == [{"version": 1, "tipo": "aviso", "corte_id": guardado.corte_id}]


def test_ca_02_4_guarda_la_fuente_si_viene(admin):
    """CA-02.4: fuente_url se guarda cuando el formulario la trae."""
    datos = FORMULARIO | {"fuente_url": "https://www.emcali.com.co/anuncio"}
    admin.cliente.post("/admin/cortes", data=datos, follow_redirects=False)
    [guardado] = cortes_guardados(admin)
    assert guardado.fuente_url == "https://www.emcali.com.co/anuncio"


def test_ca_02_4_el_corte_registrado_aparece_en_la_lista(admin):
    """CA-02.4 y CA-02.3: después de la redirección, el corte está en /admin."""
    respuesta = admin.cliente.post("/admin/cortes", data=FORMULARIO)
    assert respuesta.status_code == 200
    assert "Mantenimiento de redes" in respuesta.text


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"servicio": "gas"}, "Elige agua o energía."),
        ({"barrios": []}, "Elige al menos un barrio."),
        ({"inicio": "2026-12-06T08:00"}, "El inicio debe ser en el futuro."),
        ({"fin": "2026-12-10T07:00"}, "El fin debe ser posterior al inicio."),
        ({"descripcion": ""}, "Escribe una descripción."),
        ({"fuente_url": "ftp://a.example"}, "El enlace debe empezar por http:// o https://."),
    ],
)
def test_ca_02_6_formulario_invalido_da_422_con_el_error_y_no_guarda_nada(admin, cambios, mensaje):
    """CA-02.6: 422 en HTML con el error en español; nada guardado ni encolado."""
    respuesta = admin.cliente.post("/admin/cortes", data=FORMULARIO | cambios)

    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("text/html")
    assert mensaje in respuesta.text
    assert cortes_guardados(admin) == []
    assert admin.mensajes() == []


def test_ca_02_6_el_formulario_vuelve_con_los_valores_escritos(admin):
    """CA-02.6: servicio elegido, barrios marcados, fechas y textos como se escribieron."""
    datos = FORMULARIO | {
        "servicio": "energia",
        "descripcion": "Texto <b>escrito</b>",
        "fuente_url": "www.sin-esquema.example",
    }
    html = admin.cliente.post("/admin/cortes", data=datos).text

    assert re.search(r'<option value="energia"\s+selected>', html)
    marcados = re.findall(r'value="([^"]+)" checked>', html)
    assert sorted(marcados) == ["el-ingenio", "san-fernando-viejo"]
    assert 'value="2026-12-10T08:00"' in html and 'value="2026-12-10T18:00"' in html
    assert "Texto &lt;b&gt;escrito&lt;/b&gt;" in html
    assert 'value="www.sin-esquema.example"' in html
    assert 'action="/admin/cortes"' in html
    assert '<meta name="referrer" content="same-origin">' in html


def test_ca_02_6_formulario_vacio_da_422_y_no_el_422_en_json(admin):
    """CA-02.6: sin ningún campo no responde el 422 en JSON de F01, sino el formulario."""
    respuesta = admin.cliente.post("/admin/cortes", data={})
    assert respuesta.status_code == 422
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "Elige al menos un barrio." in respuesta.text


# CA-02.2 y CA-02.5 en prod: identidad del ALB y Scheduler (moto)

ENCABEZADO = "x-amzn-oidc-data"
ROL_SCHEDULER = "arn:aws:iam::123456789012:role/avisacorte/avisacorte-scheduler"


def jwt_del_alb(correo: str) -> str:
    def b64(datos: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(datos).encode()).decode().rstrip("=")

    return f"{b64({'alg': 'ES256'})}.{b64({'email': correo})}.firma"


@pytest.fixture
def admin_prod(entorno):
    """App en prod contra moto, con el grupo de Scheduler y la identidad de Sam en el ALB."""
    entorno.scheduler = boto3.client("scheduler", region_name="us-east-1")
    entorno.scheduler.create_schedule_group(Name="avisacorte")
    entorno.app.state.reloj = lambda: AHORA
    entorno.cliente.headers[ENCABEZADO] = jwt_del_alb("sam@ejemplo.com")
    entorno.cortes_repo = Cortes(entorno.dynamodb, TABLA_CORTES)
    return entorno


def test_ca_02_2_creado_por_es_el_correo_del_encabezado_del_alb(admin_prod):
    """CA-02.2: en prod, creado_por toma el email de x-amzn-oidc-data."""
    respuesta = admin_prod.cliente.post("/admin/cortes", data=FORMULARIO, follow_redirects=False)
    assert respuesta.status_code == 303
    [guardado] = cortes_guardados(admin_prod)
    assert guardado.creado_por == "sam@ejemplo.com"


def test_ca_02_5_crea_el_horario_de_recordatorio_en_scheduler(admin_prod):
    """CA-02.5: horario único del corte, 12 h antes, en Bogotá, hacia la cola, que se borra."""
    admin_prod.cliente.post("/admin/cortes", data=FORMULARIO, follow_redirects=False)
    [guardado] = cortes_guardados(admin_prod)

    nombre = f"avisacorte-recordatorio-{guardado.corte_id}"
    assert guardado.horario == nombre
    h = admin_prod.scheduler.get_schedule(Name=nombre, GroupName="avisacorte")
    # Inicio 10 dic 08:00 en Colombia; 12 h antes es el 9 a las 20:00.
    assert h["ScheduleExpression"] == "at(2026-12-09T20:00:00)"
    assert h["ScheduleExpressionTimezone"] == "America/Bogota"
    assert h["Target"]["Arn"] == "arn:aws:sqs:us-east-1:123456789012:avisacorte-avisos"
    assert h["Target"]["RoleArn"] == ROL_SCHEDULER
    assert json.loads(h["Target"]["Input"]) == {
        "version": 1,
        "tipo": "recordatorio",
        "corte_id": guardado.corte_id,
    }
    assert h["ActionAfterCompletion"] == "DELETE"


def test_ca_02_5_sin_horario_si_el_inicio_esta_cerca_pero_con_aviso(admin_prod):
    """CA-02.5: inicio a menos de 12 h y 1 min: sin horario ni atributo horario; aviso igual."""
    # AHORA es 7 dic 10:00 en Colombia; inicio a las 20:00 del mismo día.
    datos = FORMULARIO | {"inicio": "2026-12-07T20:00", "fin": "2026-12-07T23:00"}

    respuesta = admin_prod.cliente.post("/admin/cortes", data=datos, follow_redirects=False)

    assert respuesta.status_code == 303
    [guardado] = cortes_guardados(admin_prod)
    assert guardado.horario is None
    assert admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == []
    assert admin_prod.mensajes() == [{"version": 1, "tipo": "aviso", "corte_id": guardado.corte_id}]


def test_ca_02_6_formulario_invalido_no_crea_horario(admin_prod):
    """CA-02.6: con errores no se crea ningún horario."""
    respuesta = admin_prod.cliente.post("/admin/cortes", data=FORMULARIO | {"servicio": ""})
    assert respuesta.status_code == 422
    assert admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == []


# CA-02.8 a CA-02.10: edición (GET y POST /admin/cortes/{corte_id})

EDICION = {
    "servicio": "agua",
    "barrios": ["el-ingenio", "san-fernando-viejo"],
    "inicio": "2026-12-10T08:00",
    "fin": "2026-12-10T18:00",
    "descripcion": "Corte FUTURO",
    "fuente_url": "",
}


def test_ca_02_8_formulario_de_edicion_con_los_datos_en_hora_de_colombia(admin):
    """CA-02.8: el formulario trae servicio, barrios marcados, horas de Colombia y textos."""
    admin.cortes.crear(corte("FUTURO", servicio="energia", fuente_url="https://a.example/anuncio"))

    respuesta = admin.cliente.get("/admin/cortes/FUTURO")

    assert respuesta.status_code == 200
    html = respuesta.text
    assert 'action="/admin/cortes/FUTURO"' in html
    assert re.search(r'<option value="energia"\s+selected>', html)
    assert sorted(re.findall(r'value="([^"]+)" checked>', html)) == [
        "el-ingenio",
        "san-fernando-viejo",
    ]
    assert 'value="2026-12-10T08:00"' in html and 'value="2026-12-10T18:00"' in html
    assert ">Corte FUTURO</textarea>" in html
    assert 'value="https://a.example/anuncio"' in html
    assert '<meta name="referrer" content="same-origin">' in html


def editar(entorno, corte_id: str, **cambios):
    return entorno.cliente.post(
        f"/admin/cortes/{corte_id}", data=EDICION | cambios, follow_redirects=False
    )


def test_ca_02_9_actualiza_los_campos_y_el_mes_y_conserva_el_resto(admin):
    """CA-02.9: campos y mes nuevos; corte_id, creado_por y estado no cambian."""
    admin.cortes.crear(corte("FUTURO", creado_por="carlos@ejemplo.com"))

    respuesta = editar(
        admin,
        "FUTURO",
        servicio="energia",
        barrios=["alameda"],
        inicio="2027-01-05T08:00",
        fin="2027-01-05T12:00",
        descripcion="Nuevo horario",
        fuente_url="https://a.example/nuevo",
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin"
    assert admin.cortes.obtener("FUTURO") == Corte(
        corte_id="FUTURO",
        servicio="energia",
        barrios=["alameda"],
        inicio="2027-01-05T13:00:00Z",
        fin="2027-01-05T17:00:00Z",
        descripcion="Nuevo horario",
        estado=PROGRAMADO,
        creado_por="carlos@ejemplo.com",
        mes="2027-01",
        fuente_url="https://a.example/nuevo",
        horario="avisacorte-recordatorio-FUTURO",
    )


@pytest.mark.parametrize(
    "cambios",
    [
        {"barrios": ["el-ingenio", "san-fernando-viejo", "alameda"]},
        {"barrios": ["el-ingenio"]},
        {"inicio": "2026-12-10T09:00"},
        {"fin": "2026-12-10T19:00"},
    ],
)
def test_ca_02_9_encola_un_aviso_si_cambian_barrios_o_fechas(admin, cambios):
    """CA-02.9 (decisión 6): cambiar barrios, inicio o fin vuelve a encolar el aviso."""
    admin.cortes.crear(corte("FUTURO"))

    editar(admin, "FUTURO", **cambios)

    assert admin.mensajes() == [{"version": 1, "tipo": "aviso", "corte_id": "FUTURO"}]


@pytest.mark.parametrize(
    "cambios",
    [
        {"descripcion": "Otra descripción"},
        {"servicio": "energia"},
        {"fuente_url": "https://a.example"},
        {"barrios": ["san-fernando-viejo", "el-ingenio"]},
    ],
)
def test_ca_02_9_sin_aviso_si_no_cambian_barrios_ni_fechas(admin, cambios):
    """CA-02.9 (decisión 6): servicio, descripción, fuente u orden de barrios no re-avisan."""
    admin.cortes.crear(corte("FUTURO"))

    respuesta = editar(admin, "FUTURO", **cambios)

    assert respuesta.status_code == 303
    assert admin.mensajes() == []


def test_ca_02_9_formulario_invalido_da_422_y_no_cambia_nada(admin):
    """CA-02.9: con errores, 422 con el formulario de edición; el corte sigue igual."""
    original = corte("FUTURO")
    admin.cortes.crear(original)

    respuesta = editar(admin, "FUTURO", fin="2026-12-10T07:00", descripcion="Cambiada")

    assert respuesta.status_code == 422
    assert "El fin debe ser posterior al inicio." in respuesta.text
    assert 'action="/admin/cortes/FUTURO"' in respuesta.text
    assert ">Cambiada</textarea>" in respuesta.text
    assert admin.cortes.obtener("FUTURO") == original
    assert admin.mensajes() == []


# CA-02.10: cortes que no se pueden editar


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [("get", ""), ("post", ""), ("post", "/cancelar")],
)
def test_ca_02_10_un_corte_id_muy_largo_da_404(admin, metodo, ruta):
    """CA-02.10: un corte_id que DynamoDB rechazaría (más de 2048 bytes) da 404, no 503."""
    corte_id = "A" * 3000
    respuesta = admin.cliente.request(metodo, f"/admin/cortes/{corte_id}{ruta}", data=EDICION)

    assert respuesta.status_code == 404
    assert "no existe" in respuesta.text
    assert admin.mensajes() == []


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_ca_02_10_editar_un_corte_inexistente_da_404(admin, metodo):
    """CA-02.10: corte_id desconocido → 404 en español, sin crear nada."""
    respuesta = admin.cliente.request(metodo, "/admin/cortes/NOEXISTE", data=EDICION)

    assert respuesta.status_code == 404
    assert "no existe" in respuesta.text
    assert cortes_guardados(admin) == []
    assert admin.mensajes() == []


@pytest.mark.parametrize("metodo", ["get", "post"])
@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"estado": CANCELADO}, "El corte está cancelado."),
        ({"inicio": "2026-12-07T13:00:00Z", "fin": "2026-12-07T20:00:00Z"}, "El corte ya empezó."),
    ],
)
def test_ca_02_10_editar_un_corte_no_editable_da_409_con_el_motivo(admin, metodo, cambios, motivo):
    """CA-02.10: cancelado o ya empezado → 409 con el motivo; nada cambia ni se encola."""
    original = corte("NOEDITABLE", **cambios)
    admin.cortes.crear(original)

    respuesta = admin.cliente.request(metodo, "/admin/cortes/NOEDITABLE", data=EDICION)

    assert respuesta.status_code == 409
    assert motivo in respuesta.text
    assert admin.cortes.obtener("NOEDITABLE") == original
    assert admin.mensajes() == []


def test_ca_02_10_si_lo_cancelan_mientras_se_edita_da_409(admin, monkeypatch):
    """CA-02.10: la escritura condicional falla (otro lo canceló en medio) → 409 sin aviso."""
    admin.cortes.crear(corte("FUTURO"))
    repo = admin.app.state.cortes
    reemplazar = repo.reemplazar

    def cancelar_antes(editado):
        repo.cancelar(editado.corte_id)
        reemplazar(editado)

    monkeypatch.setattr(repo, "reemplazar", cancelar_antes)

    respuesta = editar(admin, "FUTURO", inicio="2026-12-11T08:00", fin="2026-12-11T18:00")

    assert respuesta.status_code == 409
    assert admin.cortes.obtener("FUTURO").estado == CANCELADO
    assert admin.mensajes() == []


# CA-02.9 en prod: el horario se reemplaza en Scheduler


def registrar_en_prod(entorno, **cambios) -> str:
    entorno.cliente.post("/admin/cortes", data=FORMULARIO | cambios, follow_redirects=False)
    [guardado] = cortes_guardados(entorno)
    entorno.mensajes()  # Descarta el aviso del registro.
    return guardado.corte_id


def test_ca_02_9_reemplaza_el_horario_de_recordatorio(admin_prod):
    """CA-02.9: se borra el horario anterior y se crea otro, con el mismo nombre."""
    corte_id = registrar_en_prod(admin_prod)

    editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T18:00")

    h = admin_prod.scheduler.get_schedule(
        Name=f"avisacorte-recordatorio-{corte_id}", GroupName="avisacorte"
    )
    assert h["ScheduleExpression"] == "at(2026-12-11T20:00:00)"
    assert h["ActionAfterCompletion"] == "DELETE"
    assert len(admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"]) == 1


def test_ca_02_9_si_scheduler_ya_borro_el_horario_no_es_un_error(admin_prod):
    """CA-02.9: el recordatorio ya se envió (Scheduler lo borró); editar crea uno nuevo."""
    corte_id = registrar_en_prod(admin_prod)
    nombre = f"avisacorte-recordatorio-{corte_id}"
    admin_prod.scheduler.delete_schedule(Name=nombre, GroupName="avisacorte")

    respuesta = editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T18:00")

    assert respuesta.status_code == 303
    assert admin_prod.scheduler.get_schedule(Name=nombre, GroupName="avisacorte")


def test_ca_02_9_si_el_nuevo_inicio_esta_cerca_queda_sin_horario(admin_prod):
    """CA-02.9 con CA-02.5: el horario se borra y no se crea otro; el corte queda sin horario."""
    corte_id = registrar_en_prod(admin_prod)

    editar(admin_prod, corte_id, inicio="2026-12-07T20:00", fin="2026-12-07T23:00")

    assert admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == []
    assert admin_prod.cortes_repo.obtener(corte_id).horario is None


# CA-02.10 y CA-02.11: cancelación (POST /admin/cortes/{corte_id}/cancelar)


def cancelar(entorno, corte_id: str):
    return entorno.cliente.post(f"/admin/cortes/{corte_id}/cancelar", follow_redirects=False)


@pytest.mark.parametrize(
    "cambios",
    [{}, {"inicio": "2026-12-07T13:00:00Z", "fin": "2026-12-07T20:00:00Z"}],
    ids=["futuro", "en-curso"],
)
def test_ca_02_11_cancela_el_corte_y_encola_la_cancelacion(admin, cambios):
    """CA-02.11: estado cancelado, un único mensaje cancelacion y 303; también si ya empezó."""
    original = corte("UNO", **cambios)
    admin.cortes.crear(original)

    respuesta = cancelar(admin, "UNO")

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin"
    assert admin.cortes.obtener("UNO").estado == CANCELADO
    assert admin.mensajes() == [{"version": 1, "tipo": "cancelacion", "corte_id": "UNO"}]


def test_ca_02_11_borra_el_horario_de_recordatorio(admin_prod):
    """CA-02.11: el horario del corte se borra en Scheduler."""
    corte_id = registrar_en_prod(admin_prod)

    assert cancelar(admin_prod, corte_id).status_code == 303

    assert admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == []
    assert admin_prod.mensajes() == [{"version": 1, "tipo": "cancelacion", "corte_id": corte_id}]


def test_ca_02_11_cancelar_un_corte_sin_horario_no_es_un_error(admin_prod):
    """CA-02.11: si el corte no tenía horario (o ya se ejecutó), cancelar sigue."""
    corte_id = registrar_en_prod(admin_prod, inicio="2026-12-07T20:00", fin="2026-12-07T23:00")

    assert cancelar(admin_prod, corte_id).status_code == 303
    assert admin_prod.cortes_repo.obtener(corte_id).estado == CANCELADO


def test_ca_02_10_cancelar_un_corte_inexistente_da_404(admin):
    """CA-02.10: corte_id desconocido → 404, sin crear nada ni encolar."""
    respuesta = cancelar(admin, "NOEXISTE")

    assert respuesta.status_code == 404
    assert cortes_guardados(admin) == []
    assert admin.mensajes() == []


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"estado": CANCELADO}, "El corte está cancelado."),
        ({"inicio": "2026-12-02T13:00:00Z", "fin": "2026-12-02T20:00:00Z"}, "El corte ya terminó."),
    ],
)
def test_ca_02_10_cancelar_un_corte_no_cancelable_da_409(admin, cambios, motivo):
    """CA-02.10: cancelado o ya terminado → 409 con el motivo; nada cambia ni se encola."""
    original = corte("NOCANCELABLE", **cambios)
    admin.cortes.crear(original)

    respuesta = cancelar(admin, "NOCANCELABLE")

    assert respuesta.status_code == 409
    assert motivo in respuesta.text
    assert admin.cortes.obtener("NOCANCELABLE") == original
    assert admin.mensajes() == []


def test_ca_02_10_si_otro_lo_cancela_al_mismo_tiempo_da_409(admin, monkeypatch):
    """CA-02.10: la escritura condicional falla → 409 y una sola cancelacion (la del otro)."""
    admin.cortes.crear(corte("UNO"))
    repo = admin.app.state.cortes
    cancelar_original = repo.cancelar

    def otro_cancela_antes(corte_id):
        cancelar_original(corte_id)
        cancelar_original(corte_id)

    monkeypatch.setattr(repo, "cancelar", otro_cancela_antes)

    assert cancelar(admin, "UNO").status_code == 409
    assert admin.mensajes() == []


# CA-02.12: errores de AWS

FALLA_SCHEDULER = ClientError({"Error": {"Code": "ThrottlingException"}}, "CreateSchedule")
NO_DISPONIBLE = "No pudimos completar la operación"


def rutas_con_corte(entorno) -> list[tuple[str, str, dict]]:
    """Las cinco rutas de /admin, con un corte editable sembrado."""
    entorno.cortes_repo.crear(corte("UNO"))
    return [
        ("get", "/admin", {}),
        ("post", "/admin/cortes", FORMULARIO),
        ("get", "/admin/cortes/UNO", {}),
        ("post", "/admin/cortes/UNO", EDICION | {"inicio": "2026-12-11T08:00"}),
        ("post", "/admin/cortes/UNO/cancelar", {}),
    ]


def errores_en_el_log(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]


@pytest.mark.parametrize("indice", range(5))
def test_ca_02_12_sin_tabla_de_cortes_toda_ruta_da_503(admin_prod, caplog, indice):
    """CA-02.12: si falla DynamoDB, 503 en español y el log nombra la operación."""
    metodo, ruta, datos = rutas_con_corte(admin_prod)[indice]
    admin_prod.dynamodb.delete_table(TableName=TABLA_CORTES)

    respuesta = admin_prod.cliente.request(metodo, ruta, data=datos, follow_redirects=False)

    assert respuesta.status_code == 503
    assert NO_DISPONIBLE in respuesta.text
    assert '<meta name="referrer" content="same-origin">' in respuesta.text
    [error] = errores_en_el_log(caplog)
    assert "ResourceNotFoundException" in error
    assert re.search(r"(Query|PutItem|GetItem)", error)
    assert admin_prod.mensajes() == []


@pytest.mark.parametrize("indice", range(5))
def test_ca_02_12_sin_conexion_a_aws_toda_ruta_da_503(admin_prod, monkeypatch, caplog, indice):
    """CA-02.12: un BotoCoreError (sin conexión) también da 503."""
    metodo, ruta, datos = rutas_con_corte(admin_prod)[indice]

    def sin_conexion(*_, **__):
        raise EndpointConnectionError(endpoint_url="https://dynamodb.us-east-1.amazonaws.com")

    for operacion in ("query", "get_item", "put_item", "update_item"):
        monkeypatch.setattr(admin_prod.app.state.dynamodb, operacion, sin_conexion)

    respuesta = admin_prod.cliente.request(metodo, ruta, data=datos, follow_redirects=False)

    assert respuesta.status_code == 503
    assert "EndpointConnectionError" in errores_en_el_log(caplog)[0]


def test_ca_02_12_si_falla_la_cola_el_corte_queda_guardado_con_su_horario(admin_prod):
    """CA-02.12: guardar y programar ya pasaron; el aviso no sale y no se deshace nada."""
    admin_prod.sqs.delete_queue(QueueUrl=admin_prod.cola_url)

    respuesta = admin_prod.cliente.post("/admin/cortes", data=FORMULARIO, follow_redirects=False)

    assert respuesta.status_code == 503
    [guardado] = cortes_guardados(admin_prod)
    assert admin_prod.scheduler.get_schedule(Name=guardado.horario, GroupName="avisacorte")


def test_ca_02_12_si_falla_scheduler_el_corte_queda_sin_horario_ni_aviso(
    admin_prod, monkeypatch, caplog
):
    """CA-02.12: el corte se guardó; sin horario en Scheduler y sin aviso en la cola."""

    def falla(**_):
        raise FALLA_SCHEDULER

    monkeypatch.setattr(admin_prod.app.state.horarios.cliente, "create_schedule", falla)

    respuesta = admin_prod.cliente.post("/admin/cortes", data=FORMULARIO, follow_redirects=False)

    assert respuesta.status_code == 503
    assert len(cortes_guardados(admin_prod)) == 1
    assert admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == []
    assert admin_prod.mensajes() == []
    assert "CreateSchedule: ThrottlingException" in errores_en_el_log(caplog)[0]


def test_ca_02_12_si_falla_scheduler_al_cancelar_el_corte_queda_cancelado_sin_mensaje(
    admin_prod, monkeypatch
):
    """CA-02.12: la cancelación ya se guardó; el mensaje cancelacion no sale."""
    corte_id = registrar_en_prod(admin_prod)

    def falla(**_):
        raise ClientError({"Error": {"Code": "ThrottlingException"}}, "DeleteSchedule")

    monkeypatch.setattr(admin_prod.app.state.horarios.cliente, "delete_schedule", falla)

    assert cancelar(admin_prod, corte_id).status_code == 503
    assert admin_prod.cortes_repo.obtener(corte_id).estado == CANCELADO
    assert admin_prod.mensajes() == []


def horario_de(entorno, corte_id: str) -> dict | None:
    """El horario del corte en Scheduler (moto), sin los metadatos de la respuesta."""
    nombre = f"avisacorte-recordatorio-{corte_id}"
    try:
        h = entorno.scheduler.get_schedule(Name=nombre, GroupName="avisacorte")
    except entorno.scheduler.exceptions.ResourceNotFoundException:
        return None
    h.pop("ResponseMetadata")
    return h


def test_ca_02_12_si_falla_la_cola_al_editar_el_corte_y_su_horario_ya_cambiaron(admin_prod):
    """CA-02.12: guardar y reemplazar el horario ya pasaron; el aviso no sale."""
    corte_id = registrar_en_prod(admin_prod)
    admin_prod.sqs.delete_queue(QueueUrl=admin_prod.cola_url)

    respuesta = editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T18:00")

    assert respuesta.status_code == 503
    assert admin_prod.cortes_repo.obtener(corte_id).inicio == "2026-12-12T13:00:00Z"
    assert horario_de(admin_prod, corte_id)["ScheduleExpression"] == "at(2026-12-11T20:00:00)"


def test_ca_02_12_si_falla_borrar_el_horario_al_editar_queda_el_anterior_sin_aviso(
    admin_prod, monkeypatch
):
    """CA-02.12: el corte ya cambió; el horario anterior sigue igual y no sale el aviso."""
    corte_id = registrar_en_prod(admin_prod)
    antes = horario_de(admin_prod, corte_id)

    def falla(**_):
        raise ClientError({"Error": {"Code": "ThrottlingException"}}, "DeleteSchedule")

    monkeypatch.setattr(admin_prod.app.state.horarios.cliente, "delete_schedule", falla)

    respuesta = editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T18:00")

    assert respuesta.status_code == 503
    assert admin_prod.cortes_repo.obtener(corte_id).inicio == "2026-12-12T13:00:00Z"
    assert horario_de(admin_prod, corte_id) == antes
    assert admin_prod.mensajes() == []


def test_ca_02_12_si_falla_crear_el_horario_al_editar_queda_sin_horario_ni_aviso(
    admin_prod, monkeypatch
):
    """CA-02.12: el corte ya cambió y el horario anterior se borró; no hay nuevo ni aviso."""
    corte_id = registrar_en_prod(admin_prod)

    def falla(**_):
        raise FALLA_SCHEDULER

    monkeypatch.setattr(admin_prod.app.state.horarios.cliente, "create_schedule", falla)

    respuesta = editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T18:00")

    assert respuesta.status_code == 503
    assert admin_prod.cortes_repo.obtener(corte_id).inicio == "2026-12-12T13:00:00Z"
    assert horario_de(admin_prod, corte_id) is None
    assert admin_prod.mensajes() == []


def test_ca_02_12_si_falla_la_cola_al_cancelar_el_corte_queda_cancelado_sin_horario(admin_prod):
    """CA-02.12: cancelar y borrar el horario ya pasaron; la cancelacion no sale."""
    corte_id = registrar_en_prod(admin_prod)
    admin_prod.sqs.delete_queue(QueueUrl=admin_prod.cola_url)

    assert cancelar(admin_prod, corte_id).status_code == 503
    assert admin_prod.cortes_repo.obtener(corte_id).estado == CANCELADO
    assert horario_de(admin_prod, corte_id) is None


# CA-02.9 y CA-02.10 en prod: el horario no cambia si la edición o la cancelación no pasan


def test_ca_02_9_formulario_invalido_en_prod_deja_el_horario_igual(admin_prod):
    """CA-02.9: con errores, 422; el corte y su horario en Scheduler no cambian."""
    corte_id = registrar_en_prod(admin_prod)
    corte_antes, horario_antes = (
        admin_prod.cortes_repo.obtener(corte_id),
        horario_de(admin_prod, corte_id),
    )

    respuesta = editar(admin_prod, corte_id, inicio="2026-12-12T08:00", fin="2026-12-12T07:00")

    assert respuesta.status_code == 422
    assert admin_prod.cortes_repo.obtener(corte_id) == corte_antes
    assert horario_de(admin_prod, corte_id) == horario_antes
    assert admin_prod.mensajes() == []


@pytest.mark.parametrize(("metodo", "ruta"), [("get", ""), ("post", ""), ("post", "/cancelar")])
def test_ca_02_10_un_409_en_prod_no_toca_el_horario(admin_prod, metodo, ruta):
    """CA-02.10: corte cancelado en la tabla (con su horario aún en Scheduler) → 409 sin cambios."""
    corte_id = registrar_en_prod(admin_prod)
    admin_prod.cortes_repo.cancelar(corte_id)
    corte_antes, horario_antes = (
        admin_prod.cortes_repo.obtener(corte_id),
        horario_de(admin_prod, corte_id),
    )
    datos = EDICION | {"inicio": "2026-12-12T08:00", "fin": "2026-12-12T18:00"}

    respuesta = admin_prod.cliente.request(
        metodo, f"/admin/cortes/{corte_id}{ruta}", data=datos, follow_redirects=False
    )

    assert respuesta.status_code == 409
    assert admin_prod.cortes_repo.obtener(corte_id) == corte_antes
    assert horario_de(admin_prod, corte_id) == horario_antes
    assert admin_prod.mensajes() == []


# CA-02.1 en prod: sin identidad del ALB, ningún POST escribe


@pytest.mark.parametrize(
    "ruta", ["/admin/cortes", "/admin/cortes/{id}", "/admin/cortes/{id}/cancelar"]
)
def test_ca_02_1_sin_identidad_ningun_post_cambia_tabla_cola_ni_horarios(admin_prod, ruta):
    """CA-02.1: con un formulario válido pero sin x-amzn-oidc-data, 401 y nada cambia."""
    corte_id = registrar_en_prod(admin_prod)
    cortes_antes = cortes_guardados(admin_prod)
    horarios_antes = admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"]
    del admin_prod.cliente.headers[ENCABEZADO]
    datos = EDICION | {"inicio": "2026-12-12T08:00", "fin": "2026-12-12T18:00"}

    respuesta = admin_prod.cliente.post(
        ruta.format(id=corte_id), data=datos, follow_redirects=False
    )

    assert respuesta.status_code == 401
    assert cortes_guardados(admin_prod) == cortes_antes
    assert (
        admin_prod.scheduler.list_schedules(GroupName="avisacorte")["Schedules"] == horarios_antes
    )
    assert admin_prod.mensajes() == []


# CA-02.14: logs


def test_ca_02_14_logs_sin_el_correo_completo_y_con_una_linea_por_operacion(admin_prod, caplog):
    """CA-02.14: registro, edición, cancelación y 503 no dejan el correo completo del
    administrador; cada operación deja corte_id, servicio y número de barrios."""
    caplog.set_level(logging.INFO)

    corte_id = registrar_en_prod(admin_prod)
    editar(admin_prod, corte_id, inicio="2026-12-11T08:00", fin="2026-12-11T18:00")
    cancelar(admin_prod, corte_id)
    admin_prod.dynamodb.delete_table(TableName=TABLA_CORTES)
    admin_prod.cliente.post("/admin/cortes", data=FORMULARIO)

    assert "sam@ejemplo.com" not in caplog.text
    for accion in ("registrado", "editado", "cancelado"):
        linea = f"Corte {corte_id} {accion}: agua en 2 barrio(s), por s***@ejemplo.com"
        assert linea in caplog.text
