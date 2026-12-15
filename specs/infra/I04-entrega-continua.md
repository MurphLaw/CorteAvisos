# I04 · Entrega continua

Estado: Aprobada por Sam (2026-12-14) en workflows e imagen, y por Carlos (2026-12-14) en CA-I04.4 y CA-I04.5 (proveedor OIDC y rol), con la corrección de la decisión 5 · Responsable: Sam (workflows e imagen), Carlos (proveedor OIDC y rol de despliegue) · Semana 2 (CI, rol OIDC y despliegue de la Lambda) y semana 4 (despliegue web y prueba de rollback)

## Para qué sirve

Cada merge a `main` se despliega solo, sin cortar el servicio. Si la versión nueva falla, el servicio vuelve a la anterior. Esto implementa la parte del Taller 3 sobre nuevas versiones sin apagones, y sirve a los puntos 2, 3 y 4 del objetivo final: lo que se muestra en la demo es lo que está en `main`.

El enfoque es dejar el circuito conectado antes de que exista toda la infraestructura. Los workflows se escriben y se activan desde ya. Cada parte del despliegue (Lambda y web) se enciende con una variable del repositorio cuando Carlos crea su recurso. Desde ese momento, todo PR que se fusione llega a AWS sin pasos manuales.

## Flujo

```
PR → ci.yml: pruebas (ruff + pytest) e imagen (docker build) → merge a main si pasan
push a main → deploy.yml:
  1. pruebas (las mismas de ci.yml)
  2. lambda   (si DESPLEGAR_LAMBDA = si): zip → update-function-code → espera
  3. web      (si DESPLEGAR_WEB = si):    build → ECR → task definition → servicio web → espera estabilidad
```

La Lambda va antes que la web porque consume los mensajes que la web produce. Así un tipo de mensaje nuevo nunca llega a una Lambda que no lo conoce. A cambio, cada versión de la Lambda debe seguir aceptando los mensajes de la versión anterior de la web; la validación de `version` en los mensajes ya cubre esto (`specs/02-arquitectura.md`).

## Criterios de aceptación

### Integración continua (Sam, semana 2)

- **CA-I04.1** Dado un pull request hacia `main` o un push a `main`, cuando corre `.github/workflows/ci.yml`, entonces el trabajo `pruebas` instala con `uv` (versión fija, la misma del `Dockerfile`) usando `uv sync --frozen`, y corre `uv run ruff check .` y `uv run pytest`, sin credenciales de AWS (moto). Si alguno falla, el check queda en rojo. Verificación: un PR de prueba con un error de `ruff` queda en rojo (se hace una vez, a mano).
- **CA-I04.2** Dado el mismo evento, el trabajo `imagen` construye la imagen con el `Dockerfile` sin subirla. Si el `Dockerfile` o `uv.lock` están rotos, el PR queda en rojo antes del merge.
- **CA-I04.3** (manual, parte de S1-06) La rama `main` exige los checks `pruebas` e `imagen` antes de fusionar y no acepta push directo. Se verifica en Settings → Branches del repositorio, que es público (decisión 3).

### Acceso de GitHub a AWS (Carlos, semana 2)

- **CA-I04.4** (manual, consola o CloudShell) Existen:
  - El proveedor OIDC `token.actions.githubusercontent.com`, con audiencia `sts.amazonaws.com`.
  - El rol `avisacorte-despliegue` en la ruta `/avisacorte/`, con el límite `avisacorte-limite-permisos` y las etiquetas del proyecto.

  La confianza del rol admite `sts:AssumeRoleWithWebIdentity` solo con dos condiciones `StringEquals`:
  - `aud = sts.amazonaws.com`
  - `sub = repo:<propietario>@<id-propietario>/<repositorio>@<id-repositorio>:ref:refs/heads/main` (formato que envía GitHub; ver decisión 5)

  Un workflow que corre en un PR o en otra rama no puede asumir el rol. Verificación: el despliegue desde `main` asume el rol; un `workflow_dispatch` desde otra rama falla en el paso de credenciales.
- **CA-I04.5** Los permisos del rol, en `infra/iam/politicas/avisacorte-despliegue-permisos.json`, son estos y nada más:

  | Para qué | Acciones | Recurso |
  |---|---|---|
  | Entrar a ECR | `ecr:GetAuthorizationToken` | `*` (no admite otro) |
  | Subir la imagen | `ecr:BatchCheckLayerAvailability`, `InitiateLayerUpload`, `UploadLayerPart`, `CompleteLayerUpload`, `PutImage`, `BatchGetImage` | repositorio `avisacorte-web` |
  | Nueva revisión de la tarea | `ecs:DescribeTaskDefinition`, `ecs:RegisterTaskDefinition` | `*` (no admiten otro) |
  | Etiquetar la revisión al registrarla (invariante 9) | `ecs:TagResource` con `ecs:CreateAction = RegisterTaskDefinition` | revisiones de la familia `avisacorte-web` |
  | Actualizar el servicio | `ecs:UpdateService`, `ecs:DescribeServices` | servicio `web` del clúster `avisacorte` |
  | Pasar los roles de la tarea | `iam:PassRole` con `iam:PassedToService = ecs-tasks.amazonaws.com` | los roles de ejecución y de tarea de `web` (CA-I03.12) |
  | Código de la Lambda | `lambda:UpdateFunctionCode`, `lambda:GetFunction`, `lambda:GetFunctionConfiguration` | función `avisacorte-notificador` |

  La fila de `ecs:TagResource` se agregó en I04-T05 (2026-12-14): cada revisión copia las etiquetas de la vigente, y ECS pide ese permiso para etiquetar al crear. Todas las acciones caben en el límite de permisos actual. El rol no puede leer ni escribir datos, enviar correos, cambiar IAM ni cambiar la configuración de la Lambda o del servicio. La política nombra los ARN aunque los recursos todavía no existan, así que el rol se puede crear antes que ECR y ECS.

### Despliegue (Sam: conectado y Lambda en la semana 2; web en la semana 4)

- **CA-I04.6** Dado un push a `main`, cuando corre `.github/workflows/deploy.yml`:
  - Primero corre el trabajo `pruebas` de CA-I04.1, reutilizando `ci.yml`. Si falla, no se despliega nada.
  - El workflow pide `id-token: write` y `contents: read`, y nada más.
  - Trabaja en `us-east-1`.
  - Usa el grupo de concurrencia `despliegue-prod` sin cancelar el que está en curso: dos merges seguidos se despliegan en orden.
  - Además admite `workflow_dispatch` para repetir un despliegue a mano.
- **CA-I04.7** Cada despliegue se enciende con una variable del repositorio (Settings → Secrets and variables → Actions → Variables). `DESPLEGAR_LAMBDA` y `DESPLEGAR_WEB` valen `si` para encender cada despliegue. El ARN del rol va en el secreto `ROL_DESPLIEGUE_ARN` (pestaña Secrets), no en una variable: el repositorio es público, y GitHub enmascara los secretos en los logs pero no las variables (decisión 4). Un trabajo cuya variable falta aparece como omitido (skipped), no como fallido. Sin variables, `deploy.yml` corre solo las pruebas y termina en verde: ese es el estado "conectado" de hoy.
- **CA-I04.8** El trabajo `lambda`:
  1. Arma el zip con la carpeta `notificador/` en la raíz, solo con archivos `.py` y sin `__pycache__`. No lleva dependencias: el runtime trae boto3.
  2. Muestra el contenido del zip en el log.
  3. Corre `aws lambda update-function-code` sobre `avisacorte-notificador`.
  4. Espera con `aws lambda wait function-updated-v2`.

  No toca la configuración: variables de entorno, memoria, timeout, concurrencia y trigger siguen siendo de Carlos. Cierra X-07. Verificación: después del merge, `CodeSha256` de la función cambia, y un mensaje de prueba se procesa como en F03-T14.
- **CA-I04.9** El trabajo `web` corre después de `lambda` si este terminó bien o fue omitido. Hace lo siguiente:
  1. Construye la imagen y la etiqueta `avisacorte-web:<sha completo del commit>`.
  2. La sube a ECR.
  3. Lee la task definition vigente de la familia `avisacorte-web`, cambia solo la imagen del contenedor `web` y registra una revisión nueva.
  4. Actualiza el servicio `web` del clúster `avisacorte` con esa revisión.
  5. Espera a que el servicio se estabilice, con un máximo de 15 minutos.

  No cambia variables de entorno, CPU, memoria ni roles de la tarea. Verificación: el servicio corre la revisión nueva y `GET /health` responde 200 en el subdominio.
- **CA-I04.10** (manual, una vez en la semana 4) Si se despliega una imagen cuyo `/health` falla, el circuit breaker del servicio (CA-I03.11) vuelve a la revisión anterior, y el trabajo `web` termina en rojo. El procedimiento de la prueba queda en el plan. La Lambda no tiene rollback automático: se revierte el commit y el siguiente despliegue sube el código anterior.
- **CA-I04.11** GitHub no guarda llaves de AWS. Una prueba en `tests/` revisa los archivos de `.github/workflows/` y comprueba dos cosas. La primera: ninguno usa `aws-access-key-id`, `aws-secret-access-key` ni `secrets.AWS_*`. La segunda: toda acción de terceros (`uses:`) está fijada a un SHA de commit completo y no a una etiqueta movible. La tercera: `role-to-assume` se lee del secreto `ROL_DESPLIEGUE_ARN`, nunca de una variable, para que el número de cuenta no aparezca en los logs públicos.

### Imagen para la nube (Sam, semana 2)

- **CA-I04.12** La imagen corre con un usuario sin privilegios (no root). `uvicorn` arranca con `--proxy-headers` y `--forwarded-allow-ips="*"`, para que las URLs que arma la app detrás del ALB salgan en `https`. Esto se acepta porque el grupo de seguridad solo admite tráfico del ALB (invariante 5). Una prueba sobre el `Dockerfile` comprueba la instrucción `USER` y las banderas de `uvicorn`. Cierra X-06.

## Contratos que toca

Se reflejan en `specs/02-arquitectura.md` en `/planificar`:

- Nombres de despliegue:
  - familia de task definition `avisacorte-web`;
  - contenedor `web`;
  - etiqueta de imagen = SHA del commit.

  I03 debe usar estos mismos nombres (Carlos).
- Secreto del repositorio: `ROL_DESPLIEGUE_ARN`. Variables del repositorio: `DESPLEGAR_LAMBDA` y `DESPLEGAR_WEB`. Ninguno es variable de entorno de la app.
- La configuración de la tarea y de la Lambda es de Carlos (consola o Terraform). El pipeline solo cambia código e imagen.

## Costos

- GitHub Actions: sin costo, porque el repositorio es público.
- ECR: la política de CA-I03.4 conserva 10 imágenes de unos 150 MB, cerca de USD 0,15 al mes.
- No agrega recursos con cobro por hora.

## Fuera de alcance

- Ambientes de GitHub (`environment:`) y aprobaciones manuales. Cambiarían el `sub` del token y solo existe `prod`.
- Aplicar Terraform desde el pipeline.
- Blue/green con CodeDeploy.
- Desplegar configuración (variables de entorno, tamaños) o la infraestructura.

## Cambios respecto al borrador

- El orden ahora es Lambda primero y web después (antes era al revés), por la razón que explica la sección "Flujo".
- Se agregan la activación por variables (CA-I04.7), el check de imagen en PR (CA-I04.2), la protección de `main` (CA-I04.3) y la prueba de los workflows (CA-I04.11).
- X-06 y X-07 pasan a criterios (CA-I04.12 y CA-I04.8).

## Decisiones

Respuestas de Sam del 2026-12-14:

1. X-06 entra en I04 (CA-I04.12): la primera imagen que llegue a ECR ya corre sin root y con `--proxy-headers`.
2. S4-02 (rol OIDC, Carlos) se adelanta a la semana 2, junto con `ci.yml`. Con él, `deploy.yml` queda conectado y la Lambda se despliega sola en cuanto exista (F03-T11). El trabajo `web` sigue apagado hasta S4-01.
3. El repositorio es público: la protección de `main` se aplica (CA-I04.3) y Actions no consume minutos pagados.
4. El ARN del rol va en el secreto `ROL_DESPLIEGUE_ARN` y no en la variable `AWS_ROL_DESPLIEGUE` (Sam, 2026-12-14). Con el repositorio público, los logs de Actions también lo son, y GitHub muestra las entradas de cada paso: el ARN, con el número de cuenta, quedaría a la vista. Los secretos salen enmascarados (`***`). `mask-aws-account-id: true` oculta además la cuenta en los pasos que siguen a la entrada a AWS.
5. Corrección de CA-I04.4 (aprobada por Carlos, 2026-12-14). La primera prueba desde `main` falló con `Not authorized to perform sts:AssumeRoleWithWebIdentity`. CloudTrail mostró que el `sub` del token de GitHub incluye los ID numéricos del propietario y del repositorio (`repo:<propietario>@<id>/<repositorio>@<id>:ref:refs/heads/main`), y la confianza esperaba `repo:<propietario>/<repositorio>:…`. La condición sigue siendo `StringEquals` exacta, ahora con ese formato. Los ID no cambian si se renombra o se recrea el repositorio, así que la condición es más estricta. La plantilla usa los marcadores `__PROPIETARIO_ID__` y `__REPOSITORIO_ID__`, y la guía los obtiene de la API de GitHub.

## Preguntas abiertas

Ninguna.
