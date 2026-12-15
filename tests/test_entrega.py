"""Pruebas de la entrega continua (I04): imagen y workflows, leídos como texto."""

import json
import re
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


# --- Workflows de GitHub Actions (CA-I04.1, CA-I04.2, CA-I04.11) ---

WORKFLOWS = RAIZ / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
ACCION_FIJADA = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _texto(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8")


def _usos(texto: str) -> list[str]:
    """Valores de `uses:` sin el comentario de versión."""
    return [
        linea.split("uses:", 1)[1].split("#", 1)[0].strip()
        for linea in texto.splitlines()
        if linea.strip().startswith(("uses:", "- uses:"))
    ]


def _trabajos(texto: str) -> list[str]:
    """Nombres de los trabajos: claves con dos espacios de sangría dentro de `jobs:`."""
    trabajos, dentro = [], False
    for linea in texto.splitlines():
        if not linea.startswith(" ") and linea.strip():
            dentro = linea.rstrip() == "jobs:"
            continue
        if dentro and re.match(r"^  [\w-]+:\s*$", linea):
            trabajos.append(linea.strip()[:-1])
    return trabajos


def _workflows() -> list[Path]:
    return sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))


def test_ca_i04_11_existen_los_workflows():
    assert CI in _workflows()


def test_ca_i04_11_ningun_workflow_usa_llaves_de_aws():
    for ruta in _workflows():
        texto = _texto(ruta)
        for prohibido in ("aws-access-key-id", "aws-secret-access-key", "secrets.AWS"):
            assert prohibido not in texto, f"{ruta.name} usa {prohibido}"


def test_ca_i04_11_las_acciones_externas_van_fijadas_por_sha():
    for ruta in _workflows():
        for uso in _usos(_texto(ruta)):
            if uso.startswith("./"):
                continue
            assert ACCION_FIJADA.match(uso), f"{ruta.name}: {uso} no está fijada a un SHA"


def test_ca_i04_1_ci_corre_en_pull_requests_hacia_main_y_se_puede_llamar():
    texto = _texto(CI)

    assert re.search(r"^  pull_request:\n    branches: \[main\]$", texto, re.MULTILINE)
    assert re.search(r"^  workflow_call:", texto, re.MULTILINE)


def test_ca_i04_1_ci_tiene_los_trabajos_pruebas_e_imagen():
    assert _trabajos(_texto(CI)) == ["pruebas", "imagen"]


def test_ca_i04_1_pruebas_corre_ruff_y_pytest_con_el_lock():
    texto = _texto(CI)

    for paso in ("uv sync --frozen", "uv run ruff check .", "uv run pytest"):
        assert f"run: {paso}" in texto


def test_ca_i04_1_ci_usa_la_misma_version_de_uv_que_el_dockerfile():
    version = re.search(r"ghcr\.io/astral-sh/uv:([\d.]+)", _texto(DOCKERFILE)).group(1)

    assert f'version: "{version}"' in _texto(CI)


def test_ca_i04_1_ci_no_tiene_credenciales_de_aws():
    texto = _texto(CI)

    assert "id-token" not in texto
    assert "configure-aws-credentials" not in texto
    assert re.search(r"^permissions:\n  contents: read\n", texto, re.MULTILINE)


def test_ca_i04_2_imagen_construye_el_dockerfile_sin_subirlo():
    texto = _texto(CI)

    assert "docker build" in texto
    assert "docker push" not in texto


# --- deploy.yml (CA-I04.6, CA-I04.7, CA-I04.8) ---

DEPLOY = WORKFLOWS / "deploy.yml"


def _bloque(texto: str, trabajo: str) -> str:
    """Texto de un trabajo de `jobs:`, desde su clave hasta la del siguiente."""
    lineas, dentro = [], False
    for linea in texto.splitlines():
        if re.match(r"^  [\w-]+:\s*$", linea) or (linea.strip() and not linea.startswith(" ")):
            dentro = linea == f"  {trabajo}:"
            continue
        if dentro:
            lineas.append(linea)
    return "\n".join(lineas)


def test_ca_i04_6_deploy_corre_en_push_a_main_y_a_mano():
    texto = _texto(DEPLOY)

    assert re.search(r"^  push:\n    branches: \[main\]$", texto, re.MULTILINE)
    assert re.search(r"^  workflow_dispatch:", texto, re.MULTILINE)
    assert "pull_request" not in texto


def test_ca_i04_6_deploy_pide_solo_id_token_y_lectura():
    texto = _texto(DEPLOY)

    assert re.search(
        r"^permissions:\n  id-token: write\n  contents: read\n(?!  )", texto, re.MULTILINE
    )
    assert texto.count("permissions:") == 1


def test_ca_i04_6_dos_despliegues_no_se_cruzan_ni_se_cancelan():
    texto = _texto(DEPLOY)

    assert re.search(
        r"^concurrency:\n  group: despliegue-prod\n  cancel-in-progress: false$",
        texto,
        re.MULTILINE,
    )


def test_ca_i04_6_deploy_trabaja_en_us_east_1():
    assert re.search(r"^env:\n  AWS_REGION: us-east-1$", _texto(DEPLOY), re.MULTILINE)


def test_ca_i04_6_primero_corren_las_pruebas_de_ci():
    texto = _texto(DEPLOY)

    assert _trabajos(texto)[0] == "pruebas"
    assert "uses: ./.github/workflows/ci.yml" in _bloque(texto, "pruebas")


def test_ca_i04_7_lambda_espera_las_pruebas_y_se_enciende_con_su_variable():
    lambda_ = _bloque(_texto(DEPLOY), "lambda")

    assert "needs: pruebas" in lambda_
    assert "if: vars.DESPLEGAR_LAMBDA == 'si'" in lambda_


def test_ca_i04_7_las_credenciales_salen_del_rol_por_oidc():
    lambda_ = _bloque(_texto(DEPLOY), "lambda")

    assert "aws-actions/configure-aws-credentials@" in lambda_
    assert "role-to-assume: ${{ secrets.ROL_DESPLIEGUE_ARN }}" in lambda_
    assert "aws-region: ${{ env.AWS_REGION }}" in lambda_


def test_ca_i04_8_lambda_sube_el_zip_y_espera_la_actualizacion():
    lambda_ = _bloque(_texto(DEPLOY), "lambda")

    assert "python3 -m scripts.empaquetar_lambda" in lambda_
    assert "aws lambda update-function-code" in lambda_
    assert "--function-name avisacorte-notificador" in lambda_
    assert "--zip-file fileb://dist/notificador.zip" in lambda_
    assert "aws lambda wait function-updated-v2" in lambda_


def test_ca_i04_8_el_despliegue_no_toca_la_configuracion_de_la_lambda():
    texto = _texto(DEPLOY)

    assert "update-function-configuration" not in texto
    assert "update-event-source-mapping" not in texto


# --- Trabajo web de deploy.yml (CA-I04.7, CA-I04.9) ---


def test_ca_i04_6_los_trabajos_van_en_orden_pruebas_lambda_web():
    assert _trabajos(_texto(DEPLOY)) == ["pruebas", "lambda", "web"]


def test_ca_i04_7_web_se_enciende_con_su_variable_despues_de_la_lambda():
    web = _bloque(_texto(DEPLOY), "web")

    assert "needs: [pruebas, lambda]" in web
    assert "!cancelled()" in web
    assert "needs.pruebas.result == 'success'" in web
    assert """contains(fromJSON('["success", "skipped"]'), needs.lambda.result)""" in web
    assert "vars.DESPLEGAR_WEB == 'si'" in web
    assert "role-to-assume: ${{ secrets.ROL_DESPLIEGUE_ARN }}" in web


def test_ca_i04_9_web_sube_la_imagen_con_el_sha_y_usa_el_script():
    web = _bloque(_texto(DEPLOY), "web")

    assert "/avisacorte-web:$GITHUB_SHA" in web
    assert 'docker build --tag "$IMAGEN" .' in web
    assert 'docker push "$IMAGEN"' in web
    assert 'python -m scripts.desplegar_web --imagen "$IMAGEN"' in web
    assert "services-stable" not in web


def test_ca_i04_11_los_logs_publicos_no_muestran_el_numero_de_cuenta():
    texto = _texto(DEPLOY)

    entradas = texto.count("aws-actions/configure-aws-credentials@")
    assert entradas == 2
    assert texto.count("mask-aws-account-id: true") == entradas


def test_ca_i04_11_el_arn_del_rol_va_en_un_secreto_y_no_en_una_variable():
    """Las variables se ven en los logs públicos; los secretos salen enmascarados."""
    for ruta in _workflows():
        texto = _texto(ruta)
        assert "role-to-assume: ${{ vars." not in texto, ruta.name
        assert "AWS_ROL_DESPLIEGUE" not in texto, ruta.name
