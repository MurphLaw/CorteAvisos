# F03-T11 · Lambda `avisacorte-notificador` y su cola, en la consola

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.5, CA-I03.6, CA-I03.13, CA-I03.14) · Tarea: F03-T11, parte de S3-04 · Tiempo estimado: 45 minutos

## Para qué sirve

- **SQS** (Simple Queue Service) es una cola de mensajes. La app deja ahí un mensaje cada vez que hay que avisar algo, y no espera a que se envíe el correo. La **DLQ** (*dead-letter queue*) es una segunda cola donde terminan los mensajes que fallaron 3 veces, para revisarlos después.
- **Lambda** ejecuta código sin servidor que administrar. `avisacorte-notificador` es el único componente que envía correos: AWS la despierta cuando hay mensajes en la cola, le entrega hasta 10 a la vez, y ella los convierte en correos con SES.
- **CloudWatch Logs** guarda lo que la Lambda escribe (sus `print` y logs), para ver qué pasó.

Costo: con el volumen del proyecto, Lambda y SQS quedan dentro de la capa gratuita, y ninguno cobra por hora. Los logs cuestan centavos.

## Antes de empezar

1. Entra con MFA y revisa, arriba a la derecha, que la región sea **N. Virginia (us-east-1)**. Las barandas niegan cualquier otra.
2. Tiene que existir el rol **`avisacorte-notificador`** en la ruta `/avisacorte/`, con el límite `avisacorte-limite-permisos` (tarea **F03-T12**, guía `F03-T12-rol-notificador.md`). La consola de Lambda no puede crearlo con esa ruta ni con el límite, y tus permisos exigen las dos cosas: **no uses** la opción "Create a new role with basic Lambda permissions".
3. Para la verificación del paso 7 tiene que existir el parámetro `/avisacorte/clave-tokens` (tarea **S2-04**). Sin él, la Lambda se crea igual, pero la prueba falla al leer la clave.
4. Mientras no existan las tablas (S2-04) y la identidad de SES (F03-T13), **no** envíes mensajes reales (`aviso`, `confirmacion`): fallarían y terminarían en la DLQ.
5. Sobre Terraform: el ADR-0004 (S1-10) propone escribir estos recursos en `infra/terraform/app/`. Esta guía sirve para conocerlos en la consola; el paso 9 explica cómo pasarlos luego a Terraform.

El subdominio del proyecto es `cortes.femride-demo.com` (decidido en X-02).

## 1. DLQ `avisacorte-avisos-dlq`

Si ya existe (S3-04), solo revisa que sus valores coincidan.

1. Abre **SQS → Create queue**.
2. Type: **Standard**.
3. Name: `avisacorte-avisos-dlq`.
4. Configuration → Message retention period: **14 days**. Deja lo demás como está.
5. Encryption: deja la opción por defecto (SSE-SQS).
6. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
7. **Create queue**.

## 2. Cola `avisacorte-avisos`

1. **SQS → Create queue**, tipo **Standard**, nombre `avisacorte-avisos`.
2. Configuration → Visibility timeout: **3 minutes** (180 segundos).
   Es el tiempo que un mensaje queda oculto mientras la Lambda lo procesa. Debe ser al menos 6 veces el timeout de la Lambda (30 s, paso 4), como pide CA-I03.5.
3. Message retention period: **4 days** (el valor por defecto).
4. Dead-letter queue: **Enabled**, cola `avisacorte-avisos-dlq`, **Maximum receives: 3**.
5. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
6. **Create queue**. Copia la **URL** de la cola (empieza por `https://sqs.us-east-1.amazonaws.com/`): la usarás en el paso 4.

## 3. Grupo de logs, con retención de 14 días

Si la Lambda crea su grupo de logs sola, lo crea sin vencimiento. Por eso se crea antes (CA-I03.14).

1. Abre **CloudWatch → Logs → Log groups → Create log group**.
2. Name: `/aws/lambda/avisacorte-notificador`.
3. Retention: **2 weeks (14 days)**.
4. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
5. **Create**.

## 4. Función Lambda

1. Abre **Lambda → Create function → Author from scratch**.
2. Function name: `avisacorte-notificador`.
3. Runtime: **Python 3.12**. Architecture: **x86_64**.
4. Permissions → Change default execution role → **Use an existing role** → `avisacorte-notificador`.
5. Advanced settings: deja **sin marcar** "Enable function URL" y **no** la pongas en una VPC. En una VPC necesitaría un NAT Gateway para llegar a SES, y está prohibido (invariante 5).
6. **Create function**.
7. Pestaña **Configuration → General configuration → Edit**:
   - Memory: **128 MB**;
   - Timeout: **0 min 30 sec**.

   Guarda. Con 1 correo por segundo, un lote de 10 correos tarda unos 10 segundos. 30 s deja margen.
8. **Configuration → Environment variables → Edit → Add**, una por fila:

   | Key | Value |
   | --- | --- |
   | `APP_ENV` | `prod` |
   | `REMITENTE` | `avisos@cortes.femride-demo.com` |
   | `URL_PUBLICA` | `https://cortes.femride-demo.com` |
   | `PARAM_CLAVE_TOKENS` | `/avisacorte/clave-tokens` |
   | `CORREOS_POR_SEGUNDO` | `1` |
   | `COLA_AVISOS_URL` | la URL que copiaste en el paso 2 |
   | `TABLA_BARRIOS` | `avisacorte-barrios` |
   | `TABLA_SUSCRIPCIONES` | `avisacorte-suscripciones` |
   | `TABLA_CORTES` | `avisacorte-cortes` |

   No agregues `AWS_REGION`: Lambda la pone sola y no deja cambiarla. Revisa `APP_ENV=prod` dos veces: sin ella, la Lambda no envía por SES.
9. **Configuration → Concurrency → Edit → Reserve concurrency: 1**. Guarda.
   Así nunca corren dos copias a la vez y el envío no pasa de 1 correo por segundo, la cuota de SES en sandbox.
   **Si aparece un error** que habla de un mínimo de 10 ejecuciones sin reservar (*UnreservedConcurrentExecution … minimum value of [10]*), la cuenta es nueva y tiene un límite de 10. En ese caso:
   - no reserves concurrencia;
   - en el paso 6 pon **Maximum concurrency: 2** (el mínimo que acepta);
   - cambia `CORREOS_POR_SEGUNDO` a `0.5`, para que dos copias juntas sigan en 1 correo por segundo;
   - sube el timeout (paso 4.7) a **1 min 0 sec** y la visibilidad de la cola (paso 2.2) a **6 minutes**. A medio correo por segundo, un lote de 10 tarda unos 20 segundos, y si pasa del timeout el lote entero vuelve a la cola y se repiten correos. La visibilidad sigue siendo 6 veces el timeout (CA-I03.5);
   - anótalo en F03-T11: CA-I03.6 ya admite este plan B. Si quieres, pide en **Service Quotas → AWS Lambda → Concurrent executions** subir el límite, aunque tarda días.
10. **Code → Runtime settings → Edit → Handler**: `notificador.handler.handler`. Guarda.
11. **Configuration → Tags**: `proyecto` = `avisacorte` y `responsable` = `carlos`.

## 5. Subir el código desde CloudShell

Hasta que exista `deploy.yml` (S4-03), el código se sube a mano. Abre **CloudShell** (el ícono `>_` arriba, en us-east-1):

```bash
git clone <url-del-repositorio> avisacorte
cd avisacorte/lambda
zip -r ../notificador.zip notificador -x '*__pycache__*'
aws lambda update-function-code \
  --function-name avisacorte-notificador \
  --zip-file fileb://../notificador.zip
```

- La carpeta `notificador/` debe quedar en la raíz del zip (X-07). Por eso el `zip` se corre dentro de `lambda/`.
- Si no puedes clonar el repositorio (aún no eres colaborador, S1-06), pídele a Sam el archivo `notificador.zip` y súbelo en **Code → Upload from → .zip file**.
- La Lambda solo usa Python y boto3, que ya vienen en el runtime: no hay dependencias que empaquetar.

## 6. Conectar la cola con la Lambda

1. En la función: **Add trigger → SQS**.
2. SQS queue: `avisacorte-avisos`.
3. Batch size: **10**. Batch window: **0**.
4. Marca **Report batch item failures**. Sin esto, si falla un correo del lote se reintentan los 10 y se repiten correos.
5. Maximum concurrency: déjalo vacío, salvo que estés en el caso del paso 4.9 (pon `2`).
6. Deja marcado **Activate trigger** y pulsa **Add**.

Si la consola dice que el rol no tiene permiso para leer la cola, al rol de F03-T12 le faltan `sqs:ReceiveMessage`, `sqs:DeleteMessage` o `sqs:GetQueueAttributes`.

## 7. Verificar

1. **La Lambda arranca con su configuración.** Pestaña **Test → Create new event**, nombre `lote-vacio`, cuerpo:

   ```json
   {"Records": []}
   ```

   Pulsa **Test**. Debe responder `{"batchItemFailures": []}`.
   - Si el error nombra una variable (`Falta la variable de entorno …`), revísala en el paso 4.8.
   - Si habla de SSM o de `/avisacorte/clave-tokens`, falta el parámetro (S2-04) o el permiso `ssm:GetParameter` en el rol (F03-T12).
2. **La cola dispara la Lambda.** En **SQS → avisacorte-avisos → Send and receive messages**, envía este cuerpo, que es inválido a propósito:

   ```json
   {"version": 2, "tipo": "aviso"}
   ```

   En **CloudWatch → Log groups → /aws/lambda/avisacorte-notificador** debe aparecer, en menos de un minuto, `inválido: version distinta de 1`.
3. **Los fallidos terminan en la DLQ.** El mismo mensaje se intenta 3 veces, cada 3 minutos. Unos 9 minutos después aparece en **avisacorte-avisos-dlq → Send and receive messages → Poll for messages**. Bórralo de ahí al terminar.
4. **Revisión de los criterios con Sam:**
   - CA-I03.5: cola y DLQ con 3 recepciones; visibilidad de 180 s, que es 6 veces el timeout.
   - CA-I03.6: Python 3.12, 128 MB, lotes de 10, *Report batch item failures* y concurrencia reservada 1 (o el plan B anotado). Se propone agregar a este criterio el timeout de 30 s.
   - CA-I03.13: etiquetas en las dos colas, la Lambda y el grupo de logs.
   - CA-I03.14: retención de 14 días.
5. Marca F03-T11 en `specs/features/F03-notificaciones/tasks.md` y avísale a Sam para que lo refleje en I03 y en `ROADMAP.md`.

## Qué no tocar

- Nada de Lightsail ni de otras regiones (las barandas lo niegan, pero mejor no intentarlo).
- No pongas la Lambda en una VPC ni le actives una URL pública.
- No crees el rol desde la consola de Lambda: se usa el de F03-T12.
- No cambies la visibilidad ni el `maxReceiveCount` sin cambiar también I03.
- No envíes `aviso` ni `confirmacion` reales hasta que existan las tablas y SES.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, estos recursos pasan a `infra/terraform/app/`:

| Recurso de Terraform | Qué es |
| --- | --- |
| `aws_sqs_queue.avisos_dlq` y `aws_sqs_queue.avisos` (con `redrive_policy`, `visibility_timeout_seconds = 180`) | Las dos colas |
| `aws_cloudwatch_log_group.notificador` (`retention_in_days = 14`) | El grupo de logs |
| `aws_lambda_function.notificador` (`runtime = "python3.12"`, `memory_size = 128`, `timeout = 30`, `reserved_concurrent_executions = 1`, `handler = "notificador.handler.handler"`, bloque `environment`) | La función |
| `aws_lambda_event_source_mapping.avisos` (`batch_size = 10`, `function_response_types = ["ReportBatchItemFailures"]`) | El disparador |

Para no recrear lo que hiciste a mano, se traen al estado con `terraform import` (por ejemplo, `terraform import aws_sqs_queue.avisos <url-de-la-cola>`). Como `app/` puede destruirse entre sesiones, otra opción es borrarlos en la consola y dejar que `terraform apply` los cree. Lo decide el grupo con el ADR-0004.
