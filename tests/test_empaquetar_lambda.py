"""I04 · CA-I04.8: zip de la Lambda con `notificador/` en la raíz."""

import subprocess
import sys
import zipfile
from pathlib import Path

from scripts.empaquetar_lambda import empaquetar, main

RAIZ = Path(__file__).resolve().parent.parent
LAMBDA = RAIZ / "lambda"


def _nombres(zip_path: Path) -> list[str]:
    with zipfile.ZipFile(zip_path) as archivo:
        return archivo.namelist()


def test_ca_i04_8_el_zip_lleva_notificador_en_la_raiz(tmp_path):
    destino = tmp_path / "notificador.zip"

    empaquetar(LAMBDA, destino)

    nombres = _nombres(destino)
    assert "notificador/__init__.py" in nombres
    assert "notificador/handler.py" in nombres
    assert all(nombre.startswith("notificador/") for nombre in nombres)


def test_ca_i04_8_el_zip_lleva_todos_los_modulos_del_paquete(tmp_path):
    destino = tmp_path / "notificador.zip"
    esperados = {
        ruta.relative_to(LAMBDA).as_posix()
        for ruta in (LAMBDA / "notificador").rglob("*.py")
        if "__pycache__" not in ruta.parts
    }

    empaquetar(LAMBDA, destino)

    assert set(_nombres(destino)) == esperados


def test_ca_i04_8_solo_archivos_py_y_sin_pycache(tmp_path):
    origen = tmp_path / "lambda"
    paquete = origen / "notificador"
    (paquete / "__pycache__").mkdir(parents=True)
    (paquete / "__init__.py").write_text("", encoding="utf-8")
    (paquete / "handler.py").write_text("x = 1\n", encoding="utf-8")
    (paquete / "__pycache__" / "handler.cpython-312.pyc").write_bytes(b"\x00")
    (paquete / "__pycache__" / "raro.py").write_text("", encoding="utf-8")
    (paquete / "notas.txt").write_text("no va", encoding="utf-8")
    (origen / "fuera.py").write_text("no va", encoding="utf-8")
    destino = tmp_path / "notificador.zip"

    empaquetar(origen, destino)

    assert _nombres(destino) == ["notificador/__init__.py", "notificador/handler.py"]


def test_ca_i04_8_el_handler_se_importa_desde_el_zip(tmp_path):
    destino = tmp_path / "notificador.zip"
    empaquetar(LAMBDA, destino)
    codigo = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "import notificador.handler as h; "
        "print(h.__file__); print(callable(h.handler))"
    )

    # -I: sin el directorio actual ni PYTHONPATH, para que solo el zip aporte `notificador`.
    resultado = subprocess.run(
        [sys.executable, "-I", "-c", codigo, str(destino)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=True,
    )

    archivo, es_funcion = resultado.stdout.split()
    assert archivo.startswith(str(destino))
    assert es_funcion == "True"


def test_ca_i04_8_dos_corridas_dan_el_mismo_zip(tmp_path):
    primero = tmp_path / "uno.zip"
    segundo = tmp_path / "dos.zip"

    empaquetar(LAMBDA, primero)
    empaquetar(LAMBDA, segundo)

    assert primero.read_bytes() == segundo.read_bytes()


def test_ca_i04_8_la_linea_de_comandos_escribe_y_lista_el_zip(tmp_path, capsys):
    destino = tmp_path / "dist" / "notificador.zip"

    codigo = main(["--destino", str(destino)])

    assert codigo == 0
    assert destino.exists()
    salida = capsys.readouterr().out
    assert "notificador/handler.py" in salida
    assert str(destino) in salida
