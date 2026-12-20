# F04 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F04-T01** · Sam · CA-04.1, CA-04.4, CA-04.5 · Pruebas de las funciones puras: `mes_anterior_actual_y_siguiente` (diciembre, enero y mitad de año), `proximos` (cancelado, terminado, en curso, filtro por barrio, orden por `inicio` y `corte_id`) y `en_curso`. Luego esas funciones en `app/fechas.py` y `app/cortes.py`, más `TEXTO_SERVICIO`
- [x] **F04-T02** · Sam · CA-04.1, CA-04.2, CA-04.4, CA-04.10 · Pruebas de la lista en `GET /`: orden, campos, "En curso", sin cancelados ni terminados, corte que cruza el mes, lista vacía con el formulario, descripción y fuente (y su escape), y el espía que solo ve `query` por `por-mes` con los tres meses. Ajustar `test_ca_01_13_el_unico_texto_libre_es_el_correo` al formulario `#suscripcion`. Luego la lectura en la ruta, `_cortes.html` y la sección en `inicio.html`
- [x] **F04-T03** · Sam · CA-04.5, CA-04.6, CA-04.7 · Pruebas de `GET /cortes`: filtro y nombre del barrio, barrio sin cortes, barrio desconocido (200, aviso, sin consultar, sin repetir el valor), sin barrio (303 a `/`) y `no-referrer`. Luego la ruta y `cortes.html`
- [x] **F04-T04** · Sam · CA-04.8 · Pruebas del selector en `/` y en `/cortes` (formulario `GET`, opción vacía, todos los barrios por comuna, barrio actual elegido, enlace a `/`). Luego `_selector_barrio.html` y su uso en las dos páginas
- [x] **F04-T05** · Sam · CA-04.9 · Pruebas de 503 en `/` y `/cortes` sin la tabla de cortes y con `BotoCoreError`, y del log sin la query string. Luego el manejo de errores de la lectura de cortes en las dos rutas
- [ ] **F04-T06** · Sam · CA-04.1, CA-04.5, CA-04.8 (navegador) · Verificación manual en `docker compose`: registrar cortes en `/admin` (uno en curso, uno cancelado, uno con fuente), verlos en `/`, filtrar con el selector y abrir un barrio sin cortes. Procedimiento en `README.md` y resultado aquí. Hecho: procedimiento en `README.md` (2026-12-20). Corrido por HTTP en `docker compose` (2026-12-20, Claude Code): 14/14 pasos OK, incluidos C en curso a las 12:29 y fuera de la lista tras su fin a las 12:33, B cancelado fuera, filtro por El Ingenio con el barrio elegido, Granada sin cortes, barrio desconocido 200 y sin barrio 303; logs sin errores. Falta lo que solo se ve en el navegador (Sam): aspecto de la página, "Ver anuncio original" en otra pestaña y el selector con JavaScript desactivado
- [ ] **F04-T07** · Sam y Carlos · CA-04.11 · Con el servicio en AWS, el autoscaling y el script de Locust: 50 usuarios contra `/` y `/cortes` durante 10 minutos, p95 del ALB bajo 1 s mientras el servicio escala. Resultado y captura del dashboard aquí → ver I05 (CA-I05.5)

Bloqueos:

- F04-T07 necesita el servicio web (S4-01, Carlos), su despliegue (S4-03, Sam), el autoscaling y el dashboard (S5-01 y S5-02, Carlos) y el script de Locust (S5-03, Sam; I05 en Borrador, la aprueba Carlos). Para que la lista tenga datos, también la tabla `avisacorte-cortes` (S2-04, F02-T11).
- Ninguna de F04-T01 a F04-T06 necesita AWS.
