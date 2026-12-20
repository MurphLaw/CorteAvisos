# I05 · Observabilidad y escalabilidad

Estado: Aprobada · Responsable: Carlos (CloudWatch y autoscaling), Sam (prueba de carga) · Semana 5

## Para qué sirve

Produce la evidencia de los puntos 4 y 5 del objetivo final: el servicio escala bajo carga y el equipo lo ve en un dashboard.

## Criterios de aceptación

- **CA-I05.1** Autoscaling del servicio `web`: target tracking sobre `ECSServiceAverageCPUUtilization` al 60 %, mínimo 1 y máximo 4 tareas, enfriamiento de 60 s para subir y de 300 s para bajar.
- **CA-I05.2** Alarmas con aviso por correo a Sam y Carlos (tema SNS `avisacorte-alertas`):
  - `TargetResponseTime` p95 > 1 s durante 5 min.
  - `HTTPCode_Target_5XX_Count` > 5 en 5 min.
  - `ApproximateAgeOfOldestMessage` de la cola > 5 min.
  - Mensajes visibles en la DLQ > 0.
  - `Errors` o `Throttles` de la Lambda > 0 en 5 min.
  - `Reputation.BounceRate` de SES > 2 %.
- **CA-I05.3** Dashboard `avisacorte` con: latencia p95 y peticiones del ALB, CPU y memoria del servicio, tareas en ejecución, mensajes en la cola y la DLQ, errores de la Lambda.
- **CA-I05.4** Container Insights encendido solo durante las semanas 5 y 6 (para `RunningTaskCount`), y apagado al terminar.
- **CA-I05.5** Script de Locust en `tests/carga/` con usuarios que visitan `GET /` y `GET /cortes?barrio=…`. Una corrida de 10 minutos con 50 usuarios muestra el servicio pasando de 1 a 3 o más tareas. La corrida queda grabada en video.

## Estado (2026-12-20)

- Cumplidos: CA-I05.1 (S5-01), CA-I05.2 y CA-I05.3 (S5-02), con las guías `infra/consola/S5-01-autoscaling.md` y `infra/consola/S5-02-alarmas-y-dashboard.md`.
- En curso: CA-I05.4. Container Insights está encendido desde el 2026-12-20; se cumple al apagarlo en S6-03.
- Cumplido: CA-I05.5 (S5-03). El script está en `tests/carga/`; el video y la captura del dashboard, en `evidencia/`. Con 50 usuarios, el servicio pasó de 1 a 2 tareas a los 7 minutos y a 4 al terminar la corrida. La subida es lenta para la demo: ver X-15 en `ROADMAP.md`.
