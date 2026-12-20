"""Lee los barrios del formulario de GET / para la prueba de carga (I05, CA-I05.5).

Va aparte de locustfile.py para probarlo con pytest sin instalar Locust.
"""

import re

_CASILLA_BARRIO = re.compile(r'<input type="checkbox" name="barrios" value="([^"]+)"')


def barrios_del_formulario(html: str) -> list[str]:
    """Los barrio_id de las casillas del formulario de suscripción, en el orden de la página."""
    return _CASILLA_BARRIO.findall(html)
