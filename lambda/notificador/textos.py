"""Asunto y cuerpo de los correos, en texto plano y en español (F03, CA-03.3 y CA-03.9).

Funciones puras: reciben los nombres de los barrios y los enlaces ya armados.
"""

from notificador.datos import Corte
from notificador.fechas import dia_para_asunto, para_mostrar

SERVICIOS = {"agua": "agua", "energia": "energía"}

_PREFIJO_ASUNTO = {
    "aviso": "Corte",
    "recordatorio": "Recordatorio: corte",
    "cancelacion": "Cancelado: corte",
}
_ENTRADA = {
    "aviso": "Habrá un corte programado de {servicio} en estos barrios de Cali:",
    "recordatorio": (
        "Recuerda: se acerca un corte programado de {servicio} en estos barrios de Cali:"
    ),
    "cancelacion": "Se canceló el corte programado de {servicio} en estos barrios de Cali:",
}
_FIRMA = "AvisaCorte\n"


def lugar(nombres: list[str]) -> str:
    """'San Fernando', 'San Fernando y El Ingenio' o 'San Fernando y 4 barrios más'."""
    if len(nombres) == 1:
        return nombres[0]
    if len(nombres) == 2:
        return f"{nombres[0]} y {nombres[1]}"
    return f"{nombres[0]} y {len(nombres) - 1} barrios más"


def _lista(nombres: list[str]) -> str:
    return "\n".join(f"- {nombre}" for nombre in nombres)


def correo_confirmacion(nombres: list[str], enlace: str) -> tuple[str, str]:
    texto = (
        "Hola:\n\n"
        "Pediste recibir en este correo los avisos de cortes programados de agua y energía "
        "de estos barrios de Cali:\n\n"
        f"{_lista(nombres)}\n\n"
        "Para confirmar la suscripción, abre este enlace en las próximas 48 horas:\n"
        f"{enlace}\n\n"
        "Si no pediste esta suscripción, ignora este correo: no recibirás avisos.\n\n"
        f"{_FIRMA}"
    )
    return "Confirma tu suscripción a AvisaCorte", texto


def correo_corte(
    plantilla: str, corte: Corte, nombres: list[str], enlace_baja: str
) -> tuple[str, str]:
    """Aviso, recordatorio o cancelación de un corte."""
    servicio = SERVICIOS.get(corte.servicio, corte.servicio)
    asunto = (
        f"{_PREFIJO_ASUNTO[plantilla]} de {servicio} en {lugar(nombres)} "
        f"el {dia_para_asunto(corte.inicio)}"
    )
    partes = [
        "Hola:",
        _ENTRADA[plantilla].format(servicio=servicio),
        _lista(nombres),
        f"Desde: {para_mostrar(corte.inicio)}\n"
        f"Hasta: {para_mostrar(corte.fin)}\n"
        "(hora de Colombia)",
        corte.descripcion,
    ]
    if corte.fuente_url:
        partes.append(f"Anuncio original: {corte.fuente_url}")
    partes.append(f"Para dejar de recibir estos avisos, abre este enlace:\n{enlace_baja}")
    partes.append(_FIRMA)
    return asunto, "\n\n".join(partes)
