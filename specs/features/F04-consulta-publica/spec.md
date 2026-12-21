# F04 · Consulta pública y salud del servicio

Estado: Implementada (verificada 2026-12-20; CA-04.11, la prueba de carga, no se cumplió en F04-T07: p95 del ALB de unos 1,3 s en el pico. Sam decidió dejar la configuración tal cual, X-15) · Responsable: Sam · Historias: HU-10 · Tarea: S3-03

## Para qué sirve

Muestra los próximos cortes de agua y energía a cualquier visitante, sin registrarse, y permite filtrarlos por barrio (HU-10). Además, es el tráfico que absorbe el autoscaling en la prueba de carga: el script de Locust de I05 (CA-I05.5) visita `GET /` y `GET /cortes?barrio=…`. Por eso cubre el punto 4 del objetivo final (escalabilidad). Sin F04, la prueba de carga no tiene páginas que consulten DynamoDB.

## Alcance

- Dentro:
  - `GET /`: la lista de próximos cortes se agrega a la página que ya tiene el formulario de suscripción (F01), junto con un selector de barrio para filtrar.
  - `GET /cortes?barrio=<barrio_id>`: los próximos cortes de un barrio.
  - `GET /health`: ya implementado en F00 (`tests/test_salud.py`); aquí solo se deja su criterio.
- Fuera:
  - Mapa, búsqueda por dirección y API pública en JSON.
  - Cortes cancelados o terminados, e historial de cortes pasados.
  - Cortes que empiezan después del mes siguiente (ver "Reglas").
  - Paginación: a la escala del prototipo, la lista es corta.
  - Caché de la lista: cada visita consulta DynamoDB (on-demand).
  - Cambios al formulario de suscripción de F01.

## Criterios de aceptación

- **CA-04.1** Dado que en `avisacorte-cortes` hay cortes `programado` cuyo `fin` aún no pasa, cuando se abre `GET /`, entonces la página los lista ordenados por `inicio` (y por `corte_id` si empatan). Cada corte muestra el servicio ("agua" o "energía"), los nombres de sus barrios según el catálogo, y el inicio y el fin en hora de Colombia, con el mismo formato que `/admin`. Un corte cuyo `inicio` ya pasó pero cuyo `fin` no aparece marcado "En curso". Los cortes `cancelado` y los que ya terminaron no aparecen.
- **CA-04.2** Dado que no hay cortes por mostrar, cuando se abre `GET /`, entonces la página dice "No hay cortes programados" y sigue mostrando el formulario de suscripción.
- **CA-04.3** `GET /health` responde 200 con `{"estado": "ok"}` sin consultar DynamoDB ni SQS. Ya lo cubre `tests/test_salud.py::test_ca_04_3_health_responde_ok_sin_aws`.
- **CA-04.4** Las listas de `GET /` y de `GET /cortes` salen de consultas (`Query`) al índice `por-mes`, una por mes de la ventana (ver "Reglas"), nunca de un `Scan` de `avisacorte-cortes`. El filtro por barrio y el de estado y `fin` se aplican en memoria sobre esos resultados. Se verifica con un espía sobre el cliente de DynamoDB.
- **CA-04.5** Dado un `barrio_id` del catálogo, cuando se abre `GET /cortes?barrio=<barrio_id>`, entonces la página nombra el barrio y lista solo los próximos cortes que lo incluyen, con el mismo formato y las mismas reglas de CA-04.1. Si ese barrio no tiene cortes, dice "No hay cortes programados en <nombre>".
- **CA-04.6** Dado un `barrio` que no está en el catálogo (también uno muy largo o con caracteres especiales), cuando se abre `GET /cortes?barrio=…`, entonces la respuesta es 200 con la lista vacía y el aviso "No encontramos ese barrio", sin consultar DynamoDB y sin error 500. El valor recibido no se repite sin escapar en el HTML.
- **CA-04.7** Dado `GET /cortes` sin `barrio` o con `barrio` vacío, entonces la respuesta es un 303 a `/`.
- **CA-04.8** `GET /` tiene un selector de barrio (`<select name="barrio">`, agrupado por comuna como el formulario de suscripción) dentro de un formulario `GET` a `/cortes`, de modo que filtrar funciona sin JavaScript. `GET /cortes` muestra el mismo selector, con el barrio actual elegido, y un enlace de vuelta a `/`.
- **CA-04.9** Si DynamoDB falla al leer los cortes, `GET /` y `GET /cortes` responden 503 con la página "servicio no disponible" de F01 (CA-01.17), y el log de la app registra la ruta sin la query string. El log de acceso del servidor (uvicorn) sí registra la URL completa con `?barrio=…`: es un valor público, no un dato personal, y solo el `token=` de F01 se enmascara.
- **CA-04.10** Cada corte de la lista muestra también su `descripcion` y, si tiene `fuente_url`, un enlace "Ver anuncio original" que abre en otra pestaña con `rel="noopener noreferrer"`.
- **CA-04.11** **Verificación manual** en la semana 5 (Sam y Carlos, S5-03, con I05 · CA-I05.5): con 50 usuarios concurrentes de Locust contra `GET /` y `GET /cortes`, la latencia p95 medida por el ALB (`TargetResponseTime`) se mantiene bajo 1 segundo mientras el servicio escala. No se verifica con pytest.

## Reglas y validaciones

- **Ventana de "próximos cortes"** (decisión 3): se consultan los meses anterior, actual y siguiente, en UTC, porque `mes` se calcula del `inicio` en UTC (`02-arquitectura.md`). El mes anterior hace falta porque F02 no limita la duración de un corte: uno que empezó el 30 de noviembre y termina el 1 de diciembre sigue en curso. De esos resultados se muestran los `programado` con `fin` posterior a ahora. No aparecen los cortes que empiezan después del mes siguiente ni los que empezaron antes del mes anterior y todavía no terminan.
- "Ahora" sale del reloj de la app (`app.state.reloj`), como en F02, para poder probarlo.
- El `barrio` recibido se compara tal cual con los `barrio_id` del catálogo en memoria (ADR-0006). No se valida su forma con otra regla ni se usa para consultar DynamoDB.
- Las páginas públicas usan la política de referrer `no-referrer` (`02-arquitectura.md`).
- Se usan los nombres del glosario: `corte`, `barrio`, `servicio`, `fuente_url`. El texto del servicio es "agua" o "energía", igual que en los correos (F03).

## Dependencias

- Infraestructura: tabla `avisacorte-cortes` con índice `por-mes` (I03, S2-04, Carlos; pendiente). Para CA-04.11: servicio detrás del ALB con health check en `/health` (I03, S4-01) y autoscaling, alarmas y dashboard (I05, S5-01 y S5-02).
- Otras features: F02 crea los cortes y su lectura por `por-mes` (`app/cortes.py`, `de_los_meses`). F01 da la página `/`, el catálogo por comuna y la página de 503.
- Al planificar, actualizar en `specs/02-arquitectura.md`:
  - la fila de `GET /` (lista y selector);
  - la de `GET /cortes` (barrio desconocido: 200 con aviso; sin barrio: 303 a `/`; 503);
  - la ventana de meses de la consulta pública.

## Preguntas abiertas

Ninguna. Decisiones de Sam (2026-12-19):

1. La lista pública muestra la `descripcion` y el enlace a la fuente (CA-04.10).
2. `GET /cortes` sin `barrio` o con `barrio` vacío responde 303 a `/` (CA-04.7).
3. La ventana pasa a mes anterior, actual y siguiente (CA-04.4 y "Reglas"). Así, un corte que cruza el cambio de mes no desaparece mientras está en curso.
