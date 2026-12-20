"""La prueba de carga lee bien los barrios de la página real (I05 · CA-I05.5).

La corrida de 10 minutos es manual (S5-03); aquí se comprueba que el locustfile encuentra
todos los barrios del catálogo en GET /, sin instalar Locust.
"""

from tests.carga.formulario import barrios_del_formulario


def test_ca_i05_5_lee_todos_los_barrios_del_formulario(entorno):
    html = entorno.cliente.get("/").text

    assert sorted(barrios_del_formulario(html)) == sorted(
        ["alameda", "el-ingenio", "san-fernando-viejo", "granada", "versalles", "el-lido"]
    )


def test_ca_i05_5_sin_formulario_no_hay_barrios():
    assert barrios_del_formulario("<p>Servicio no disponible</p>") == []
