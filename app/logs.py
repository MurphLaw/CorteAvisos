"""Utilidades de log de la app (F01, CA-01.15). El formato JSON llega con S4-04."""


def enmascarar(correo: str) -> str:
    """ana@ejemplo.com → a***@ejemplo.com. Igual que en la Lambda, que no se puede importar."""
    usuario, arroba, dominio = correo.partition("@")
    if not arroba or not usuario:
        return "***"
    return f"{usuario[0]}***@{dominio}"
