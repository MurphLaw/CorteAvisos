# Constitución de AvisaCorte

Versión 1 · noviembre de 2026 · Cambia solo por acuerdo de Sam y Carlos, con un ADR.

## 1. Objetivo final

Entregar, en menos de 6 semanas, un prototipo funcional en AWS que resuelva un problema real de Cali: avisar por correo los cortes programados de agua y energía a quien vive en los barrios afectados. Se presenta en vivo en el subdominio propio y debe demostrar:

1. Suscripción con doble confirmación y baja con un clic.
2. Registro de un corte en el panel `/admin` y llegada del aviso a los suscriptores del barrio.
3. Recordatorio automático 12 horas antes del corte.
4. Escalabilidad: el servicio web pasa de 1 a 3 o más tareas bajo una prueba de carga.
5. Monitoreo: dashboard de CloudWatch con latencia, errores, cola y tareas en ejecución.

Cualquier trabajo que no sirva a uno de estos cinco puntos espera hasta después de la demo.

## 2. Alcance

Dentro: suscripciones, panel de administración con login, registro, edición y cancelación de cortes, avisos y recordatorios por correo, página pública de próximos cortes, despliegue continuo, monitoreo y autoscaling.

Fuera (trabajo futuro): leer automáticamente los anuncios de EMCALI, SMS o WhatsApp, app móvil, cortes no programados, varios entornos (solo existe `prod`), modelos de ML.

## 3. Invariantes de arquitectura

1. Región única: `us-east-1`.
2. El servicio web corre como contenedor en ECS Fargate detrás de un Application Load Balancer con HTTPS (certificado de ACM).
3. Ninguna petición web envía correos. La API guarda y encola en SQS; solo la Lambda `notificador` llama a SES.
4. Datos en DynamoDB on-demand. No se usa RDS.
5. Las tareas de ECS van en subredes públicas con IP pública, y su grupo de seguridad solo acepta tráfico del ALB. No se crea NAT Gateway.
6. `/admin` se protege en el ALB con Cognito. La app no implementa login propio.
7. Los recordatorios son horarios únicos de EventBridge Scheduler en zona `America/Bogota`, con destino la cola de avisos.
8. Fechas guardadas en UTC (ISO 8601); se muestran en hora de Colombia.
9. Todo recurso lleva las etiquetas `proyecto=avisacorte` y `responsable=<sam|carlos>`, y su nombre empieza por `avisacorte-`.
10. Los roles de IAM de la app viven en la ruta `/avisacorte/` y llevan el límite de permisos `avisacorte-limite-permisos`.

Cambiar un invariante exige un ADR en `specs/decisiones/`.

## 4. Principios de desarrollo (SDD)

1. Spec antes que código. Sin spec aprobada no hay implementación.
2. Trazabilidad: cada criterio de aceptación (`CA-xx.y`) tiene al menos una prueba que lo nombra, y cada tarea nombra el criterio que atiende.
3. Lo más simple que cumpla la spec. Nada de abstracciones "por si acaso".
4. Una tarea a la vez, en commits pequeños que referencian la tarea (`F01-T03: …`).
5. Si al implementar aparece algo no previsto, se detiene y se propone un cambio de spec.

## 5. Calidad

- Python 3.12, FastAPI, Jinja2, boto3, Pydantic v2. Gestor de dependencias: `uv`.
- Pruebas con pytest; AWS simulado con moto. `ruff` sin errores.
- Configuración solo por variables de entorno (ver `specs/02-arquitectura.md`).
- Logs en JSON hacia stdout, sin correos completos (se enmascaran: `s***@dominio.com`).
- `GET /health` responde 200 sin depender de servicios externos.

## 6. Seguridad

- Ningún secreto en el repositorio. La clave que firma los tokens de confirmación y baja vive en SSM Parameter Store.
- GitHub Actions entra a AWS por OIDC, sin llaves de larga duración.
- Mínimo privilegio: un rol por componente (tarea de ECS, Lambda, Scheduler, despliegue).
- Solo se guarda el correo del suscriptor y sus barrios.

## 7. Costos

- Presupuesto del proyecto: USD 35 (escenario A de la hoja "Presupuesto AWS — AvisaCorte"), con alertas en USD 17,50 y USD 28.
- Prohibido sin ADR: NAT Gateway, RDS, instancias EC2, más de un ALB, Container Insights encendido fuera de las semanas 5 y 6.
- Desarrollo local hasta la semana 3. El ALB y el servicio se crean en la semana 4.

## 8. Idioma y convenciones

- Documentación, interfaz, mensajes de commit y correos en español.
- Lenguaje del dominio en español en código, rutas, tablas y mensajes: `barrio`, `corte`, `suscripcion`, `aviso`, `recordatorio`. El resto de identificadores técnicos puede ir en inglés (`handler`, `repository`).
- Sin tildes ni eñes en identificadores de código.

## 9. Definición de terminado

Una tarea está terminada cuando:

1. Sus criterios de aceptación tienen pruebas que pasan.
2. `uv run pytest` y `uv run ruff check .` pasan.
3. La spec, el plan y la arquitectura siguen siendo ciertos (o se actualizaron en el mismo cambio).
4. Está marcada en `tasks.md` y en `ROADMAP.md`.
5. Si toca AWS, el recurso existe y la spec de infra correspondiente lo refleja.

## 10. Roles

- Sam (código) y Carlos (AWS) aprueban specs y ADRs de su área; la constitución la aprueban los dos.
- Claude Code propone, implementa y verifica, pero no aplica cambios de infraestructura ni cambia esta constitución por su cuenta.
