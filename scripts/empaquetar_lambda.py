"""Arma el zip de la Lambda notificador (I04 · CA-I04.8).

El zip lleva la carpeta `notificador/` en la raíz, solo con archivos `.py` y sin
`__pycache__`, para que el handler `notificador.handler.handler` se importe tal cual.
No lleva dependencias: el runtime de Python 3.12 de Lambda ya trae boto3.

Uso: python -m scripts.empaquetar_lambda [--origen lambda] [--destino dist/notificador.zip]
"""

import argparse
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "lambda"
DESTINO = RAIZ / "dist" / "notificador.zip"
PAQUETE = "notificador"

# Fecha y permisos fijos: el mismo código da el mismo zip (y el mismo CodeSha256).
FECHA_FIJA = (1980, 1, 1, 0, 0, 0)
PERMISOS = 0o644 << 16


def archivos(origen: Path) -> list[Path]:
    """Módulos `.py` del paquete, en orden, sin los de `__pycache__`."""
    return sorted(
        ruta
        for ruta in (origen / PAQUETE).rglob("*.py")
        if "__pycache__" not in ruta.relative_to(origen).parts
    )


def empaquetar(origen: Path, destino: Path) -> list[str]:
    """Escribe el zip en `destino` y devuelve los nombres que lleva."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    nombres = []
    with zipfile.ZipFile(destino, "w") as archivo:
        for ruta in archivos(origen):
            nombre = ruta.relative_to(origen).as_posix()
            entrada = zipfile.ZipInfo(nombre, date_time=FECHA_FIJA)
            entrada.compress_type = zipfile.ZIP_DEFLATED
            entrada.external_attr = PERMISOS
            archivo.writestr(entrada, ruta.read_bytes())
            nombres.append(nombre)
    return nombres


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Arma el zip de la Lambda notificador.")
    parser.add_argument("--origen", type=Path, default=ORIGEN)
    parser.add_argument("--destino", type=Path, default=DESTINO)
    args = parser.parse_args(argv)

    nombres = empaquetar(args.origen, args.destino)
    for nombre in nombres:
        print(nombre)
    print(f"{len(nombres)} archivos en {args.destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
