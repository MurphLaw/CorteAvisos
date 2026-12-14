"""Pruebas de la entrega continua (I04): imagen y workflows, leídos como texto."""

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DOCKERFILE = RAIZ / "Dockerfile"


def _instrucciones(dockerfile: Path) -> list[tuple[str, str]]:
    """Instrucciones del Dockerfile como (INSTRUCCION, argumentos), uniendo líneas con `\\`."""
    instrucciones = []
    actual = ""
    for linea in dockerfile.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if not actual and (not limpia or limpia.startswith("#")):
            continue
        if limpia.endswith("\\"):
            actual += limpia[:-1] + " "
            continue
        actual += limpia
        nombre, _, argumentos = actual.partition(" ")
        instrucciones.append((nombre.upper(), argumentos.strip()))
        actual = ""
    return instrucciones


def test_ca_i04_12_la_imagen_corre_sin_root():
    usuarios = [args for nombre, args in _instrucciones(DOCKERFILE) if nombre == "USER"]

    assert usuarios, "El Dockerfile no fija un usuario: la imagen correría como root"
    usuario = usuarios[-1].split(":")[0]
    assert usuario not in {"root", "0"}


def test_ca_i04_12_el_usuario_se_fija_despues_de_instalar_dependencias():
    nombres = [nombre for nombre, _ in _instrucciones(DOCKERFILE)]

    ultimo_run = max(i for i, nombre in enumerate(nombres) if nombre == "RUN")
    ultimo_user = max(i for i, nombre in enumerate(nombres) if nombre == "USER")
    assert ultimo_user > ultimo_run


def test_ca_i04_12_uvicorn_confia_en_las_cabeceras_del_alb():
    comandos = [args for nombre, args in _instrucciones(DOCKERFILE) if nombre == "CMD"]

    assert len(comandos) == 1
    cmd = json.loads(comandos[0])
    assert cmd[0] == "uvicorn"
    assert "--proxy-headers" in cmd
    assert cmd[cmd.index("--forwarded-allow-ips") + 1] == "*"
