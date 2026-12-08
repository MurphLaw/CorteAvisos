"""Validación del formulario de corte de /admin (F02, CA-02.6 y CA-02.7).

Función pura: recibe los campos como texto, el catálogo y la hora. La ruta vuelve a mostrar
el formulario con los errores, cada uno junto a su campo.
"""

from dataclasses import dataclass
from datetime import datetime

from app.cortes import SERVICIOS
from app.fechas import a_texto_utc, desde_hora_colombia

LARGO_MAXIMO = 500


@dataclass
class DatosCorte:
    servicio: str
    barrios: list[str]
    inicio: str
    fin: str
    descripcion: str
    fuente_url: str | None


def _fecha(texto: str) -> datetime | None:
    try:
        return desde_hora_colombia(texto.strip())
    except ValueError:
        return None


def validar_corte(
    campos: dict, catalogo, ahora: datetime
) -> tuple[DatosCorte | None, dict[str, str]]:
    """Devuelve (datos, {}) si el formulario es válido, o (None, {campo: mensaje})."""
    errores: dict[str, str] = {}

    servicio = campos["servicio"].strip()
    if servicio not in SERVICIOS:
        errores["servicio"] = "Elige agua o energía."

    barrios = list(dict.fromkeys(campos["barrios"]))
    if not barrios:
        errores["barrios"] = "Elige al menos un barrio."
    elif catalogo.faltantes(barrios):
        # No se repite lo que llegó: con las casillas, solo pasa si alteran el formulario.
        errores["barrios"] = "Hay barrios que no están en el catálogo."

    inicio, fin = _fecha(campos["inicio"]), _fecha(campos["fin"])
    if inicio is None:
        errores["inicio"] = "Escribe la fecha y la hora de inicio."
    elif inicio <= ahora:
        errores["inicio"] = "El inicio debe ser en el futuro."
    if fin is None:
        errores["fin"] = "Escribe la fecha y la hora de fin."
    elif inicio is not None and fin <= inicio:
        errores["fin"] = "El fin debe ser posterior al inicio."

    # El navegador envía cada salto de línea como CRLF, pero para maxlength cuenta uno.
    descripcion = campos["descripcion"].replace("\r\n", "\n").strip()
    if not descripcion:
        errores["descripcion"] = "Escribe una descripción."
    elif len(descripcion) > LARGO_MAXIMO:
        errores["descripcion"] = f"La descripción admite hasta {LARGO_MAXIMO} caracteres."

    fuente_url = campos["fuente_url"].strip() or None
    if fuente_url is not None:
        if not fuente_url.startswith(("http://", "https://")):
            errores["fuente_url"] = "El enlace debe empezar por http:// o https://."
        elif len(fuente_url) > LARGO_MAXIMO:
            errores["fuente_url"] = f"El enlace admite hasta {LARGO_MAXIMO} caracteres."

    if errores:
        return None, errores
    return (
        DatosCorte(
            servicio=servicio,
            barrios=barrios,
            inicio=a_texto_utc(inicio),
            fin=a_texto_utc(fin),
            descripcion=descripcion,
            fuente_url=fuente_url,
        ),
        errores,
    )
