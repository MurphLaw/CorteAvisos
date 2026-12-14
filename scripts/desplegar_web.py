"""Despliega una imagen nueva en el servicio web de ECS (I04 · CA-I04.9 y CA-I04.10).

1. Lee la task definition vigente de la familia `avisacorte-web` (con sus etiquetas).
2. Registra una revisión que solo cambia la imagen del contenedor `web`.
3. Actualiza el servicio `web` del clúster `avisacorte` con esa revisión.
4. Espera hasta que el despliegue primario use la revisión nueva y quede `COMPLETED`.

No usa `aws ecs wait services-stable`: esa espera también termina bien cuando el circuit
breaker ya volvió a la revisión anterior, porque el servicio queda estable con la versión
vieja. Aquí un rollback, un despliegue `FAILED` o 15 minutos sin terminar son un error.

Uso: python -m scripts.desplegar_web --imagen <registro>/avisacorte-web:<sha>
"""

import argparse
import copy
import sys
import time
from collections.abc import Callable

import boto3

REGION = "us-east-1"
CLUSTER = "avisacorte"
SERVICIO = "web"
FAMILIA = "avisacorte-web"
CONTENEDOR = "web"
PLAZO_SEGUNDOS = 15 * 60
INTERVALO_SEGUNDOS = 15

# Campos que devuelve describe_task_definition y que register_task_definition no acepta.
SOLO_LECTURA = (
    "taskDefinitionArn",
    "revision",
    "status",
    "requiresAttributes",
    "compatibilities",
    "registeredAt",
    "registeredBy",
    "deregisteredAt",
)


class ErrorDespliegue(Exception):
    """El despliegue no terminó con la revisión nueva en servicio."""


def nueva_definicion(actual: dict, imagen: str) -> dict:
    """Copia de la task definition vigente con otra imagen en el contenedor `web`."""
    nueva = {
        campo: copy.deepcopy(valor) for campo, valor in actual.items() if campo not in SOLO_LECTURA
    }
    contenedores = [c for c in nueva.get("containerDefinitions", []) if c["name"] == CONTENEDOR]
    if len(contenedores) != 1:
        raise ErrorDespliegue(f"La task definition {FAMILIA} no tiene el contenedor {CONTENEDOR}")
    contenedores[0]["image"] = imagen
    return nueva


def _primario(ecs) -> dict:
    respuesta = ecs.describe_services(cluster=CLUSTER, services=[SERVICIO])
    servicios = respuesta.get("services", [])
    if not servicios:
        raise ErrorDespliegue(
            f"No se encontró el servicio {SERVICIO} en {CLUSTER}: {respuesta.get('failures')}"
        )
    return next(d for d in servicios[0]["deployments"] if d["status"] == "PRIMARY")


def esperar_despliegue(
    ecs,
    arn: str,
    plazo: float = PLAZO_SEGUNDOS,
    intervalo: float = INTERVALO_SEGUNDOS,
    reloj: Callable[[], float] = time.monotonic,
    dormir: Callable[[float], None] = time.sleep,
) -> None:
    """Termina cuando la revisión `arn` es la primaria y su despliegue quedó `COMPLETED`."""
    inicio = reloj()
    while True:
        primario = _primario(ecs)
        estado = primario.get("rolloutState")
        if primario["taskDefinition"] != arn:
            raise ErrorDespliegue(
                f"El servicio volvió a la revisión anterior ({primario['taskDefinition']}): "
                "el circuit breaker hizo rollback"
            )
        if estado == "FAILED":
            raise ErrorDespliegue(f"El despliegue falló: {primario.get('rolloutStateReason')}")
        if estado == "COMPLETED":
            return
        if reloj() - inicio >= plazo:
            raise ErrorDespliegue(
                f"El despliegue no terminó en {int(plazo // 60)} minutos (estado {estado})"
            )
        print(f"Despliegue en curso ({estado}); se revisa otra vez en {intervalo:g} s", flush=True)
        dormir(intervalo)


def desplegar(ecs, imagen: str, **espera) -> str:
    """Registra la revisión con `imagen`, actualiza el servicio y espera. Devuelve el ARN."""
    vigente = ecs.describe_task_definition(taskDefinition=FAMILIA, include=["TAGS"])
    definicion = nueva_definicion(vigente["taskDefinition"], imagen)
    etiquetas = vigente.get("tags") or []
    registro = ecs.register_task_definition(
        **definicion, **({"tags": etiquetas} if etiquetas else {})
    )
    arn = registro["taskDefinition"]["taskDefinitionArn"]
    print(f"Revisión registrada: {arn.rsplit('/', 1)[-1]}", flush=True)

    ecs.update_service(cluster=CLUSTER, service=SERVICIO, taskDefinition=arn)
    print(f"Servicio {SERVICIO} actualizado; esperando el despliegue", flush=True)
    esperar_despliegue(ecs, arn, **espera)
    print("Despliegue completado", flush=True)
    return arn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Despliega una imagen en el servicio web.")
    parser.add_argument("--imagen", required=True, help="<registro>/avisacorte-web:<etiqueta>")
    args = parser.parse_args(argv)

    try:
        desplegar(boto3.client("ecs", region_name=REGION), args.imagen)
    except ErrorDespliegue as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
