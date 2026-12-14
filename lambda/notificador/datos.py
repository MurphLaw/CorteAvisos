"""Lo que la Lambda lee de DynamoDB (F03): cortes, suscripciones confirmadas y nombres de barrios.

Solo lectura y sin Scan (CA-03.4). Las lecturas llegan con F03-T05.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Corte:
    """Los campos de avisacorte-cortes que usan los correos. Fechas en UTC (invariante 8)."""

    corte_id: str
    servicio: str
    barrios: list[str]
    inicio: str
    fin: str
    descripcion: str
    estado: str
    fuente_url: str | None = None
