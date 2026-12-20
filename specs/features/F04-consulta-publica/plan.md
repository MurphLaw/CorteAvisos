# F04 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-12-20

## Enfoque

F04 reutiliza lo que ya existe: la lectura por el índice `por-mes` de F02 (`Cortes.de_los_meses`), el catálogo en memoria de F01 (ADR-0006), el reloj de la app (`app.state.reloj`), el formato de fechas de `/admin` (`para_mostrar`) y la página de 503 de F01. Lo nuevo es una función pura, `proximos(cortes, ahora, barrio=None)`, que filtra en memoria (estado `programado`, `fin` posterior a ahora y, si se pide, el barrio) y ordena por `inicio` y `corte_id`. A eso se suman la ventana de tres meses en `app/fechas.py`, la lista y el selector en `GET /`, y la ruta `GET /cortes`. Cada visita hace tres `Query` al índice `por-mes`, sin `Scan` ni caché (CA-04.4). Un barrio desconocido se detecta en el catálogo en memoria y no consulta DynamoDB (CA-04.6). No se agregan dependencias, variables de entorno ni recursos de AWS.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `app/fechas.py` | `mes_anterior_actual_y_siguiente(ahora)`: tres `YYYY-MM` en UTC, con el cambio de año (enero → diciembre del año anterior; diciembre → enero del siguiente). `mes_actual_y_siguiente` (F02) no cambia | CA-04.4 |
| `app/cortes.py` | `TEXTO_SERVICIO = {"agua": "agua", "energia": "energía"}`, el mismo texto de los correos (`lambda/notificador/textos.py`, que la app no puede importar). `en_curso(corte, ahora)`: `inicio <= ahora < fin`. `proximos(cortes, ahora, barrio=None)`: deja los `programado` con `fin > ahora` y, si hay `barrio`, los que lo incluyen; ordena por `(inicio, corte_id)`. `de_los_meses` no cambia | CA-04.1, CA-04.5 |
| `app/rutas/paginas.py` | `GET /`: además del catálogo, lee `cortes.de_los_meses(mes_anterior_actual_y_siguiente(ahora))`, aplica `proximos` y pasa filas a la plantilla: texto del servicio, nombres de los barrios (`catalogo.nombres`), inicio y fin con `para_mostrar`, "En curso", `descripcion` y `fuente_url`. `GET /cortes`: con `barrio` vacío o ausente, 303 a `/`; si `catalogo.faltantes([barrio])`, 200 con el aviso y sin leer cortes; si no, la lista filtrada y el nombre del barrio. Un error de DynamoDB (catálogo o cortes) en las dos rutas da `_no_disponible`, que ya registra la ruta sin la query string | CA-04.1, CA-04.2, CA-04.5, CA-04.6, CA-04.7, CA-04.9, CA-04.10 |
| `app/plantillas/_cortes.html` (nueva) | Lista de cortes: servicio, barrios, "Del <inicio> al <fin>", "En curso", descripción y, si hay fuente, "Ver anuncio original" con `target="_blank" rel="noopener noreferrer"`. Mensaje vacío configurable | CA-04.1, CA-04.2, CA-04.5, CA-04.10 |
| `app/plantillas/_selector_barrio.html` (nueva) | `<form method="get" action="/cortes">` con `<select name="barrio">`: primera opción vacía "Elige un barrio" y un `<optgroup label="Comuna N">` por comuna, en el orden de `catalogo.por_comuna()`, con la opción del barrio actual `selected`. Sin JavaScript | CA-04.8 |
| `app/plantillas/inicio.html` | Sección "Próximos cortes" (selector y lista) **después** del formulario de suscripción, que no cambia | CA-04.1, CA-04.2, CA-04.8 |
| `app/plantillas/cortes.html` (nueva) | Título con el nombre del barrio (o "No encontramos ese barrio"), selector, lista y enlace "Ver todos los cortes" a `/`. Hereda `base.html`, con `no-referrer`. No repite el valor de `barrio` recibido | CA-04.5, CA-04.6, CA-04.8 |
| `tests/test_paginas.py` | `test_ca_01_13_el_unico_texto_libre_es_el_correo` revisa solo el formulario `#suscripcion`, no toda la página (ver "Contratos") | CA-01.13 (sin cambio de criterio) |
| `README.md` | Procedimiento de verificación manual de F04 en `docker compose` | CA-04.1, CA-04.5, CA-04.8 |

## Contratos usados

- **Rutas** (`02-arquitectura.md`, actualizado en este mismo cambio):
  - `GET /`: ahora también lista los próximos cortes y tiene el selector de barrio.
  - `GET /cortes?barrio=<barrio_id>`: 200 con la lista; un barrio desconocido da 200 con un aviso y sin consultar; sin `barrio`, 303 a `/`; 503 si falla DynamoDB.
- **Tabla** `avisacorte-cortes` e índice `por-mes`, sin cambios. En `02-arquitectura.md` se agrega que la consulta pública lee los meses anterior, actual y siguiente (UTC).
- **Catálogo** en memoria (ADR-0006): `faltantes`, `nombres` y `por_comuna`, sin cambios.
- **CA-01.13** dice "el formulario tiene un campo de correo y una lista con todos los barrios … sin campo de texto libre". La prueba actual exige que no haya ningún `<select>` en toda la página, lo que es más estricto que el criterio y choca con el selector de CA-04.8. Se corrige la prueba para que revise solo el formulario de suscripción; el criterio de F01 no cambia. Queda anotado en la bitácora.

## Infraestructura necesaria

| Recurso | Spec | Responsable | Estado (`ROADMAP.md`) | Bloquea |
| --- | --- | --- | --- | --- |
| Tabla `avisacorte-cortes` con índice `por-mes` | I03 (CA-I03.2), F02-T11, guía S2-04 | Carlos | S2-04 pendiente | Solo la corrida en AWS, no el código |
| Servicio web detrás del ALB, con health check en `/health` | I03, S4-01 | Carlos | Pendiente | F04-T07 |
| Autoscaling, alarmas y dashboard | I05, S5-01 y S5-02 | Carlos | Pendiente; I05 en Borrador | F04-T07 |
| Script de Locust en `tests/carga/` | I05 (CA-I05.5), S5-03 | Sam | Pendiente; I05 en Borrador (la aprueba Carlos) | F04-T07 |

F04-T01 a F04-T06 se hacen y se prueban en local con moto y `docker compose`, sin AWS. No hay tareas nuevas de Carlos: F04 usa la tabla de F02-T11 y el servicio de S4-01.

## Pruebas

Las pruebas nuevas van en `tests/test_consulta_publica.py`, con el fixture `entorno` (moto). El reloj se fija como en `tests/test_admin.py` (`app.state.reloj = lambda: AHORA`) y los cortes se siembran con `Cortes.crear`. Para CA-04.4 se cambia `app.state.cortes` por un `Cortes` con un espía sobre su cliente de DynamoDB, que registra las operaciones y sus parámetros. Las funciones puras se prueban sin moto.

| Criterio | Prueba | Simulación |
| --- | --- | --- |
| CA-04.1 | `test_ca_04_1_proximos_filtra_y_ordena` (función: cancelado, terminado, en curso, empates por `corte_id`). `test_ca_04_1_inicio_lista_los_proximos_por_inicio` (HTML: servicio "energía", nombres de barrios, fechas con `para_mostrar`, orden). `test_ca_04_1_en_curso` (función: límites de `inicio` y `fin`). `test_ca_04_1_texto_del_servicio_igual_a_los_correos`. `test_ca_04_1_la_lista_va_despues_del_formulario`. `test_ca_04_1_marca_en_curso`. `test_ca_04_1_no_muestra_cancelados_ni_terminados`. `test_ca_04_1_corte_que_cruza_el_mes_sigue_en_la_lista` (empezó el mes anterior y aún no termina) | moto, reloj fijo |
| CA-04.2 | `test_ca_04_2_sin_cortes_lo_dice_y_mantiene_el_formulario` | moto |
| CA-04.3 | Ya cubierto: `tests/test_salud.py::test_ca_04_3_health_responde_ok_sin_aws` | — |
| CA-04.4 | `test_ca_04_4_ventana_de_tres_meses`, parametrizada (diciembre, enero, mitad de año y 31 de diciembre en Colombia, que ya es enero en UTC). `test_ca_04_4_inicio_y_cortes_solo_consultan_por_mes`, parametrizada (`/` y `/cortes?barrio=el-ingenio`): el espía solo ve `query` con `IndexName="por-mes"` y los tres meses, y ningún `scan` sobre `avisacorte-cortes` | espía sobre moto |
| CA-04.5 | `test_ca_04_5_proximos_filtra_por_barrio` (función). `test_ca_04_5_filtra_por_barrio_y_lo_nombra` (HTML: nombre del barrio, orden por `inicio`, "En curso", formato, y sin otros barrios, cancelados ni terminados). `test_ca_04_5_barrio_sin_cortes_lo_dice` | moto |
| CA-04.6 | `test_ca_04_6_barrio_desconocido_da_aviso_sin_consultar`, parametrizada (`no-existe`, 3000 caracteres, `<script>alert(1)</script>`): 200, aviso, el espía no ve operaciones de cortes y el valor no aparece en el HTML | espía |
| CA-04.7 | `test_ca_04_7_sin_barrio_redirige_a_inicio` (`/cortes` y `/cortes?barrio=`): 303 con `Location: /` | moto |
| CA-04.8 | `test_ca_04_8_inicio_tiene_selector_por_comuna` (formulario `GET` a `/cortes`, `select name="barrio"`, opción vacía, todos los `barrio_id` del catálogo y grupos en orden). `test_ca_04_8_cortes_marca_el_barrio_y_enlaza_a_inicio`. `test_ca_04_8_barrio_desconocido_tambien_tiene_selector` | moto |
| CA-04.9 | `test_ca_04_9_sin_tabla_de_cortes_da_503` y `test_ca_04_9_sin_conexion_a_dynamodb_da_503` (`EndpointConnectionError`, un `BotoCoreError`), las dos parametrizadas (`/` y `/cortes?barrio=el-ingenio`): 503 con la página de F01, y el log de la app tiene la ruta pero no `barrio=`. El log de acceso de uvicorn queda fuera (ver CA-04.9) | moto, `monkeypatch` |
| CA-04.10 | `test_ca_04_10_muestra_descripcion_y_fuente` (enlace con `target="_blank"` y `rel="noopener noreferrer"`). `test_ca_04_10_sin_fuente_no_hay_enlace`. `test_ca_04_10_la_descripcion_se_escapa` | moto |
| CA-04.11 | Verificación manual de Sam y Carlos con Locust y el dashboard (F04-T07, con I05 · CA-I05.5) | — |
| Reglas | `test_f04_paginas_publicas_usan_no_referrer` (`/cortes`) | moto |

## Riesgos

- **Pruebas de F01 sobre `GET /`.** `test_ca_01_13_agrupa_por_comuna_en_orden_y_por_nombre` busca la primera aparición de cada nombre en la página. Si la lista de cortes o el selector quedaran antes del formulario, podrían adelantar un nombre. Por eso la sección de F04 va después del formulario, y el selector usa el mismo orden por comuna. Además, esa prueba y la de texto libre se acotaron al formulario de suscripción (`solo_el_formulario_de_suscripcion`), así que ya no dependen del orden de la página.
- **Carga.** Cada visita a `/` hace tres `Query`. En on-demand el costo de 10 minutos de Locust es de centavos, pero la latencia de DynamoDB pesa en el p95. Si CA-04.11 no se cumple, la salida es una caché corta en memoria. Eso exige un cambio de spec (hoy está "Fuera").
- **CPU para el autoscaling.** Las páginas consultan más DynamoDB de lo que usan CPU, así que la regla del 60 % de CPU (I05) puede tardar en disparar con 50 usuarios. Lo calibran Sam y Carlos en S5-03 (número de usuarios o umbral); no cambia el código de F04.
- **El catálogo falla antes que los cortes.** En `GET /` se lee primero el catálogo, así que el 503 por la tabla de barrios (CA-01.17) sigue igual.
