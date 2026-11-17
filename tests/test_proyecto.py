import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_ca_00_1_pyproject_declara_python_312_ruff_y_pytest():
    """CA-00.1: pyproject.toml declara Python 3.12 y configura ruff y pytest."""
    datos = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))

    assert datos["project"]["requires-python"] == ">=3.12,<3.13"
    assert "ruff" in datos["tool"]
    assert "ini_options" in datos["tool"]["pytest"]
