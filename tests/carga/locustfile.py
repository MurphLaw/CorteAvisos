"""Prueba de carga de AvisaCorte (I05 · CA-I05.5; F04 · CA-04.11).

Cada usuario simulado es un vecino que abre la página de inicio y consulta los próximos cortes
de barrios al azar. Solo hace GET / y GET /cortes?barrio=…: no se suscribe, no entra a /admin
y no encola correos.

Cómo correrla: tests/carga/README.md.
"""

import random

from formulario import barrios_del_formulario
from locust import HttpUser, between, task
from locust.exception import StopUser


class Vecino(HttpUser):
    # Entre 1 y 3 segundos entre una página y otra, como alguien que lee y hace clic.
    wait_time = between(1, 3)

    def on_start(self):
        # Los barrios salen del formulario de la propia página, así que siempre son del
        # catálogo cargado en AWS.
        with self.client.get("/", name="/", catch_response=True) as respuesta:
            self.barrios = barrios_del_formulario(respuesta.text)
            if not self.barrios:
                respuesta.failure("GET / no trae barrios en el formulario")
                raise StopUser()

    @task(1)
    def inicio(self):
        self.client.get("/", name="/")

    @task(2)
    def cortes_del_barrio(self):
        # Todas las consultas se agrupan en una fila de las estadísticas. El nombre va en ASCII
        # porque la consola de Windows no muestra bien "…".
        barrio = random.choice(self.barrios)
        self.client.get("/cortes", params={"barrio": barrio}, name="/cortes?barrio=[barrio]")
