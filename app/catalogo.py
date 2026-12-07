"""Catálogo de barrios de avisacorte-barrios, leído una sola vez por proceso (F01, CA-01.14).

El catálogo casi nunca cambia y GET / es la página más pedida en la prueba de carga, así que
no se consulta DynamoDB en cada petición. Si se recarga la tabla, cada tarea ve el cambio al
reiniciar (un despliegue las reinicia).
"""

import threading
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Barrio:
    barrio_id: str
    codigo_oficial: str
    nombre: str
    comuna: str
    tipo: str


def _sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold()


def _orden_comuna(comuna: str) -> tuple:
    # Las comunas son números (1 a 22): "2" va antes que "10".
    return (0, int(comuna), "") if comuna.isdigit() else (1, 0, comuna)


class Catalogo:
    def __init__(self, dynamodb, tabla: str):
        self._dynamodb = dynamodb
        self._tabla = tabla
        self._barrios: dict[str, Barrio] | None = None
        self._lock = threading.Lock()

    def _todos(self) -> dict[str, Barrio]:
        if self._barrios is None:
            with self._lock:
                if self._barrios is None:
                    barrios = self._leer()
                    # Una tabla vacía es un catálogo aún sin cargar: no se guarda, para que
                    # la app lo vea en cuanto se cargue, sin reiniciar.
                    if barrios:
                        self._barrios = barrios
                    return barrios
        return self._barrios

    def _leer(self) -> dict[str, Barrio]:
        barrios, parametros = {}, {"TableName": self._tabla}
        while True:
            pagina = self._dynamodb.scan(**parametros)
            for item in pagina.get("Items", []):
                barrio = Barrio(**{campo: item[campo]["S"] for campo in Barrio.__annotations__})
                barrios[barrio.barrio_id] = barrio
            if "LastEvaluatedKey" not in pagina:
                return barrios
            parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]

    def faltantes(self, barrio_ids: list[str]) -> list[str]:
        """Los barrio_id que no están en el catálogo, en el orden recibido."""
        todos = self._todos()
        return [b for b in barrio_ids if b not in todos]

    def nombres(self, barrio_ids: list[str]) -> list[str]:
        """Nombres para mostrar; un barrio que ya no está en el catálogo se muestra por su id."""
        todos = self._todos()
        return [todos[b].nombre if b in todos else b for b in barrio_ids]

    def por_comuna(self) -> list[tuple[str, list[Barrio]]]:
        """Comunas en orden numérico, cada una con sus barrios por nombre (sin tildes)."""
        comunas: dict[str, list[Barrio]] = {}
        for barrio in self._todos().values():
            comunas.setdefault(barrio.comuna, []).append(barrio)
        return [
            (comuna, sorted(comunas[comuna], key=lambda b: _sin_tildes(b.nombre)))
            for comuna in sorted(comunas, key=_orden_comuna)
        ]
