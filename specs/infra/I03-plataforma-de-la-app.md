# I03 · Plataforma de la app

Estado: Borrador · Responsable: Carlos (Terraform), Sam (revisión) · Semanas 2 a 4

## Para qué sirve

Crea los recursos de AWS donde corre AvisaCorte, con los nombres y contratos de `specs/02-arquitectura.md`. Todo en Terraform (`infra/terraform/`), salvo que el ADR-0004 diga otra cosa.

## Criterios de aceptación

Semana 2:

- **CA-I03.1** Estado remoto de Terraform en un bucket S3 `avisacorte-tfstate-<id>` con versionado y cifrado, y bloqueo de estado.
- **CA-I03.2** Tablas `avisacorte-barrios`, `avisacorte-suscripciones` (índice `por-email`) y `avisacorte-cortes` (índice `por-mes`), en modo on-demand.
- **CA-I03.3** Parámetro `SecureString` `/avisacorte/clave-tokens` en SSM con un valor aleatorio de 32 bytes codificado en base64 (por ejemplo, `openssl rand -base64 32`), generado fuera del repositorio. La app y la Lambda usan ese texto tal cual como clave, sin decodificarlo (contrato "Tokens" de `specs/02-arquitectura.md`).

Semana 3:

- **CA-I03.4** Repositorio de ECR `avisacorte-web`, con escaneo al subir y una política que conserva las 10 imágenes más recientes.
- **CA-I03.5** Cola `avisacorte-avisos` y DLQ `avisacorte-avisos-dlq` (3 recepciones máximas). El tiempo de visibilidad de la cola es al menos 6 veces el timeout de la Lambda.
- **CA-I03.6** Lambda `avisacorte-notificador` (Python 3.12, 128 MB), mapeada a la cola con lotes de 10 y `ReportBatchItemFailures`, y concurrencia reservada de 1 mientras SES esté en sandbox. Si la cuenta no deja reservar concurrencia (límite de 10 ejecuciones de las cuentas nuevas), el plan B es: sin concurrencia reservada, *maximum concurrency* de 2 en el disparador y `CORREOS_POR_SEGUNDO=0.5`, para que dos copias juntas no pasen de 1 correo por segundo. Hoy está con el plan B (2026-12-20).
- **CA-I03.7** Grupo de horarios `avisacorte` en EventBridge Scheduler y rol `avisacorte-scheduler` que solo puede enviar mensajes a la cola.
- **CA-I03.8** Pool de usuarios de Cognito `avisacorte-admins`, sin registro abierto, con los usuarios de Sam y Carlos, y un cliente de aplicación para el ALB.

Semana 4:

- **CA-I03.9** Clúster de ECS `avisacorte` y servicio `web` en Fargate (0,25 vCPU, 0,5 GB), en subredes públicas de la VPC por defecto con IP pública, y grupo de seguridad que solo acepta tráfico del ALB. La definición de tarea fija `APP_ENV=prod` de forma explícita: si falta, la app arranca en modo local y firma los tokens con la clave de desarrollo, que es pública.
- **CA-I03.10** ALB `avisacorte-alb` en dos zonas: el listener 80 redirige a 443; el 443 usa el certificado de I02; la regla `/admin*` autentica con Cognito antes de reenviar; el health check es `/health`.
- **CA-I03.11** El servicio usa rolling update (mínimo 100 %, máximo 200 %) con circuit breaker y rollback activados.
- **CA-I03.12** Roles en la ruta `/avisacorte/` con el límite de permisos: ejecución de tareas (ECR y logs), tarea web (tablas, cola, Scheduler, SSM y `iam:PassRole` solo sobre el rol del Scheduler) y Lambda (tablas en lectura, cola, SES, SSM y logs).
- **CA-I03.13** Todos los recursos llevan `proyecto=avisacorte` y `responsable=<sam|carlos>`.
- **CA-I03.14** Los logs tienen una retención de 14 días.

## Estado (2026-12-20)

- Cumplidos: CA-I03.2 y CA-I03.3 (S2-04); CA-I03.4 a CA-I03.8 (F03-T11, F03-T12 y S3-04, con el plan B de concurrencia de CA-I03.6); CA-I03.9, CA-I03.10 y CA-I03.12 (S4-01, comprobados con `curl` y en el navegador).
- Cumplidos también: CA-I03.11 (circuit breaker), CA-I03.13 (etiquetas) y CA-I03.14 (retención de logs), con los puntos 3 a 5 de la verificación de `infra/consola/S4-01-c-ecs-y-dns.md` (cierre de S4-01).
- Postergado: CA-I03.1 (estado de Terraform). Los recursos se crearon en consola y CloudShell hasta que se decida S1-10.

## Cómo se verifica

`terraform plan` sin cambios después del `apply`, y una revisión en consola de cada recurso con Sam.
