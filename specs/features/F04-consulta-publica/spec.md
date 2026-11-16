# F04 · Consulta pública y salud del servicio

Estado: Borrador · Responsable: Sam · Historias: HU-10

## Para qué sirve

Muestra los próximos cortes sin registrarse. Es también el tráfico que absorbe el autoscaling en la prueba de carga. Cubre el punto 4 del objetivo final.

## Alcance

- Dentro: `GET /`, `GET /cortes?barrio=…`, `GET /health`.
- Fuera: mapa, búsqueda por dirección, API pública en JSON.

## Criterios de aceptación

- **CA-04.1** Dado que hay cortes `programado` cuyo fin aún no pasa, cuando se abre `GET /`, entonces se listan ordenados por inicio, con servicio, barrios y horario en hora de Colombia. Los cortes terminados o cancelados no aparecen.
- **CA-04.2** Dado un `barrio` del catálogo, cuando se abre `GET /cortes?barrio=<barrio_id>`, entonces solo aparecen los cortes que incluyen ese barrio. Un barrio desconocido muestra la lista vacía con un aviso, no un error 500.
- **CA-04.3** `GET /health` responde 200 con `{"estado": "ok"}` sin consultar DynamoDB ni SQS.
- **CA-04.4** Las consultas usan el índice `por-mes` (mes actual y siguiente), nunca un `Scan` de la tabla.
- **CA-04.5** Con 50 usuarios concurrentes de Locust contra `GET /` y `GET /cortes`, la latencia p95 medida por el ALB se mantiene bajo 1 s mientras el servicio escala. Se verifica en la semana 5, no con pytest.

## Dependencias

- Infraestructura: tabla `avisacorte-cortes` con índice `por-mes` (I03); health check del target group en `/health` (I03); autoscaling y alarmas (I05).
- F02 crea los cortes.

## Preguntas abiertas

- Ninguna por ahora.
