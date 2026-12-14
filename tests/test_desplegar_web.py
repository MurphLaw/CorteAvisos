"""I04 · CA-I04.9 y CA-I04.10: revisión nueva de la task definition y espera del servicio."""

import pytest

from scripts.desplegar_web import (
    CLUSTER,
    FAMILIA,
    SERVICIO,
    ErrorDespliegue,
    desplegar,
    esperar_despliegue,
    main,
    nueva_definicion,
)

IMAGEN_VIEJA = "123456789012.dkr.ecr.us-east-1.amazonaws.com/avisacorte-web:aaa"
IMAGEN_NUEVA = "123456789012.dkr.ecr.us-east-1.amazonaws.com/avisacorte-web:bbb"
ARN_VIEJO = "arn:aws:ecs:us-east-1:123456789012:task-definition/avisacorte-web:7"
ARN_NUEVO = "arn:aws:ecs:us-east-1:123456789012:task-definition/avisacorte-web:8"


def _definicion_vigente() -> dict:
    """Lo que devuelve `describe_task_definition` en `taskDefinition`."""
    return {
        "taskDefinitionArn": ARN_VIEJO,
        "family": FAMILIA,
        "revision": 7,
        "status": "ACTIVE",
        "taskRoleArn": "arn:aws:iam::123456789012:role/avisacorte/avisacorte-web-tarea",
        "executionRoleArn": "arn:aws:iam::123456789012:role/avisacorte/avisacorte-web-ejecucion",
        "networkMode": "awsvpc",
        "requiresCompatibilities": ["FARGATE"],
        "cpu": "256",
        "memory": "512",
        "containerDefinitions": [
            {
                "name": "web",
                "image": IMAGEN_VIEJA,
                "environment": [{"name": "APP_ENV", "value": "prod"}],
                "portMappings": [{"containerPort": 8080}],
            }
        ],
        "requiresAttributes": [{"name": "com.amazonaws.ecs.capability.logging-driver.awslogs"}],
        "compatibilities": ["EC2", "FARGATE"],
        "registeredAt": "2026-12-14T10:00:00-05:00",
        "registeredBy": "arn:aws:iam::123456789012:user/carlos",
    }


def _despliegue(arn, estado, rollout, razon=""):
    return {
        "status": estado,
        "taskDefinition": arn,
        "rolloutState": rollout,
        "rolloutStateReason": razon,
    }


class EcsFalso:
    """Cliente de ECS que devuelve en orden las respuestas de `describe_services`."""

    def __init__(self, estados=()):
        self.estados = list(estados)
        self.llamadas = []

    def describe_task_definition(self, **kwargs):
        self.llamadas.append(("describe_task_definition", kwargs))
        return {
            "taskDefinition": _definicion_vigente(),
            "tags": [
                {"key": "proyecto", "value": "avisacorte"},
                {"key": "responsable", "value": "carlos"},
            ],
        }

    def register_task_definition(self, **kwargs):
        self.llamadas.append(("register_task_definition", kwargs))
        return {"taskDefinition": {**kwargs, "taskDefinitionArn": ARN_NUEVO, "revision": 8}}

    def update_service(self, **kwargs):
        self.llamadas.append(("update_service", kwargs))
        return {"service": {}}

    def describe_services(self, **kwargs):
        self.llamadas.append(("describe_services", kwargs))
        despliegues = self.estados.pop(0) if len(self.estados) > 1 else self.estados[0]
        return {"services": [{"serviceName": SERVICIO, "deployments": despliegues}]}

    def nombres(self):
        return [nombre for nombre, _ in self.llamadas]


class Reloj:
    def __init__(self):
        self.ahora = 0.0
        self.esperas = []

    def __call__(self):
        return self.ahora

    def dormir(self, segundos):
        self.esperas.append(segundos)
        self.ahora += segundos


# --- nueva_definicion ---


def test_ca_i04_9_cambia_solo_la_imagen_del_contenedor_web():
    actual = _definicion_vigente()

    nueva = nueva_definicion(actual, IMAGEN_NUEVA)

    assert nueva["containerDefinitions"][0]["image"] == IMAGEN_NUEVA
    esperado = _definicion_vigente()
    esperado["containerDefinitions"][0]["image"] = IMAGEN_NUEVA
    for campo in ("family", "taskRoleArn", "executionRoleArn", "cpu", "memory", "networkMode"):
        assert nueva[campo] == esperado[campo]
    assert nueva["containerDefinitions"] == esperado["containerDefinitions"]


def test_ca_i04_9_quita_los_campos_que_register_no_acepta():
    nueva = nueva_definicion(_definicion_vigente(), IMAGEN_NUEVA)

    for campo in (
        "taskDefinitionArn",
        "revision",
        "status",
        "requiresAttributes",
        "compatibilities",
        "registeredAt",
        "registeredBy",
    ):
        assert campo not in nueva


def test_ca_i04_9_no_modifica_la_definicion_vigente():
    actual = _definicion_vigente()

    nueva_definicion(actual, IMAGEN_NUEVA)

    assert actual == _definicion_vigente()


def test_ca_i04_9_sin_contenedor_web_no_registra_nada():
    actual = _definicion_vigente()
    actual["containerDefinitions"][0]["name"] = "otro"

    with pytest.raises(ErrorDespliegue, match="web"):
        nueva_definicion(actual, IMAGEN_NUEVA)


# --- esperar_despliegue ---


def test_ca_i04_9_termina_bien_cuando_la_revision_nueva_completa():
    ecs = EcsFalso(
        [
            [
                _despliegue(ARN_NUEVO, "PRIMARY", "IN_PROGRESS"),
                _despliegue(ARN_VIEJO, "ACTIVE", ""),
            ],
            [_despliegue(ARN_NUEVO, "PRIMARY", "COMPLETED")],
        ]
    )
    reloj = Reloj()

    esperar_despliegue(ecs, ARN_NUEVO, plazo=900, intervalo=15, reloj=reloj, dormir=reloj.dormir)

    assert reloj.esperas == [15]
    _, kwargs = ecs.llamadas[0]
    assert kwargs == {"cluster": CLUSTER, "services": [SERVICIO]}


def test_ca_i04_10_falla_si_el_circuit_breaker_vuelve_a_la_revision_anterior():
    ecs = EcsFalso(
        [
            [_despliegue(ARN_NUEVO, "PRIMARY", "IN_PROGRESS")],
            # Rollback: el despliegue nuevo queda FAILED y el primario vuelve a la revisión vieja.
            [
                _despliegue(ARN_VIEJO, "PRIMARY", "IN_PROGRESS"),
                _despliegue(ARN_NUEVO, "ACTIVE", "FAILED", "circuit breaker"),
            ],
            [_despliegue(ARN_VIEJO, "PRIMARY", "COMPLETED")],
        ]
    )
    reloj = Reloj()

    with pytest.raises(ErrorDespliegue, match="anterior"):
        esperar_despliegue(
            ecs, ARN_NUEVO, plazo=900, intervalo=15, reloj=reloj, dormir=reloj.dormir
        )


def test_ca_i04_10_falla_si_el_despliegue_queda_failed():
    ecs = EcsFalso([[_despliegue(ARN_NUEVO, "PRIMARY", "FAILED", "tareas que no arrancan")]])
    reloj = Reloj()

    with pytest.raises(ErrorDespliegue, match="tareas que no arrancan"):
        esperar_despliegue(
            ecs, ARN_NUEVO, plazo=900, intervalo=15, reloj=reloj, dormir=reloj.dormir
        )


def test_ca_i04_9_falla_si_pasa_el_plazo():
    ecs = EcsFalso([[_despliegue(ARN_NUEVO, "PRIMARY", "IN_PROGRESS")]])
    reloj = Reloj()

    with pytest.raises(ErrorDespliegue, match="15 minutos"):
        esperar_despliegue(
            ecs, ARN_NUEVO, plazo=900, intervalo=15, reloj=reloj, dormir=reloj.dormir
        )

    assert reloj.ahora == 900


def test_ca_i04_9_falla_si_el_servicio_no_existe():
    class SinServicio(EcsFalso):
        def describe_services(self, **kwargs):
            return {"services": [], "failures": [{"reason": "MISSING"}]}

    reloj = Reloj()

    with pytest.raises(ErrorDespliegue, match="MISSING"):
        esperar_despliegue(
            SinServicio(), ARN_NUEVO, plazo=900, intervalo=15, reloj=reloj, dormir=reloj.dormir
        )


# --- desplegar y línea de comandos ---


def test_ca_i04_9_registra_la_revision_con_las_etiquetas_y_actualiza_el_servicio():
    ecs = EcsFalso([[_despliegue(ARN_NUEVO, "PRIMARY", "COMPLETED")]])
    reloj = Reloj()

    arn = desplegar(ecs, IMAGEN_NUEVA, reloj=reloj, dormir=reloj.dormir)

    assert arn == ARN_NUEVO
    assert ecs.nombres() == [
        "describe_task_definition",
        "register_task_definition",
        "update_service",
        "describe_services",
    ]
    _, descripcion = ecs.llamadas[0]
    assert descripcion == {"taskDefinition": FAMILIA, "include": ["TAGS"]}
    _, registro = ecs.llamadas[1]
    assert registro["containerDefinitions"][0]["image"] == IMAGEN_NUEVA
    assert {"key": "proyecto", "value": "avisacorte"} in registro["tags"]
    _, actualizacion = ecs.llamadas[2]
    assert actualizacion == {"cluster": CLUSTER, "service": SERVICIO, "taskDefinition": ARN_NUEVO}


def test_ca_i04_10_la_linea_de_comandos_devuelve_1_si_el_despliegue_falla(monkeypatch, capsys):
    ecs = EcsFalso([[_despliegue(ARN_NUEVO, "PRIMARY", "FAILED", "health check")]])
    monkeypatch.setattr("scripts.desplegar_web.boto3.client", lambda *a, **k: ecs)

    codigo = main(["--imagen", IMAGEN_NUEVA])

    assert codigo == 1
    assert "health check" in capsys.readouterr().err


def test_ca_i04_9_la_linea_de_comandos_usa_us_east_1(monkeypatch):
    ecs = EcsFalso([[_despliegue(ARN_NUEVO, "PRIMARY", "COMPLETED")]])
    regiones = []

    def cliente(servicio, region_name=None):
        regiones.append((servicio, region_name))
        return ecs

    monkeypatch.setattr("scripts.desplegar_web.boto3.client", cliente)

    assert main(["--imagen", IMAGEN_NUEVA]) == 0
    assert regiones == [("ecs", "us-east-1")]


def test_ca_i04_9_register_acepta_la_revision_nueva_con_moto():
    """botocore rechaza parámetros desconocidos: la copia solo lleva campos registrables."""
    import boto3
    from moto import mock_aws

    with mock_aws():
        ecs = boto3.client("ecs", region_name="us-east-1")
        ecs.register_task_definition(
            family=FAMILIA,
            networkMode="awsvpc",
            requiresCompatibilities=["FARGATE"],
            cpu="256",
            memory="512",
            executionRoleArn="arn:aws:iam::123456789012:role/avisacorte/avisacorte-web-ejecucion",
            containerDefinitions=[{"name": "web", "image": IMAGEN_VIEJA, "essential": True}],
            tags=[{"key": "proyecto", "value": "avisacorte"}],
        )
        vigente = ecs.describe_task_definition(taskDefinition=FAMILIA, include=["TAGS"])

        nueva = nueva_definicion(vigente["taskDefinition"], IMAGEN_NUEVA)
        registrada = ecs.register_task_definition(**nueva, tags=vigente["tags"])

    assert registrada["taskDefinition"]["revision"] == 2
    assert registrada["taskDefinition"]["containerDefinitions"][0]["image"] == IMAGEN_NUEVA
