# Pendientes para la demo

Para: Sam y Carlos · Revisado: 2026-12-20, al cerrar la semana 5 · La demo es en la semana 6 (21–27 dic)

Esta es la lista de trabajo, en el orden en que conviene hacerla. Cada pendiente lleva su ID de `ROADMAP.md`. El estado oficial sigue en `ROADMAP.md`: cuando termines algo, márcalo allá.

## Cómo están los cinco puntos de la demo

| Punto (constitución, sección 1) | Estado | Qué falta |
| --- | --- | --- |
| 1. Suscripción con doble confirmación y baja | Bloqueado | El correo (sección 1 de esta lista) |
| 2. Corte en `/admin` y aviso a los suscriptores | Bloqueado | El correo. El panel ya funciona en AWS |
| 3. Recordatorio 12 horas antes | Bloqueado | El correo, y decidir cómo se muestra en vivo (1.4) |
| 4. Escalabilidad de 1 a 3 o más tareas | Funciona | Escala de 1 a 4, pero lento, y el p95 llegó a 1,3 s: decidir X-15 (sección 2) |
| 5. Dashboard de CloudWatch | Listo | Nada |

## 1. Correo: bloquea los puntos 1, 2 y 3

Va en este orden. Cada paso necesita el anterior.

### 1.1 X-14: lo que falta corregir del dominio

Guía: `infra/consola/X-14-correccion-dominio.md`.

| Paso de la guía | Estado | Cómo se sabe |
| --- | --- | --- |
| 1. Barandas de Carlos (Sam) | Casi seguro hecho: falta confirmar | Carlos creó registros bajo `cortes.femride-demo.com` (la validación del certificado y el alias del ALB). Con las barandas viejas, Route 53 se los habría negado |
| 2.1 Borrar la identidad de SES `cortes.demride-demo.com` | **Pendiente** | S1-05 sigue bloqueada por esto |
| 2.2 Identidad `cortes.femride-demo.com` con Easy DKIM | **Pendiente** | |
| 2.2 Registro DMARC | Hecho | El DNS público ya responde `"v=DMARC1; p=none"` en `_dmarc.cortes.femride-demo.com` (CA-I02.2) |
| 2.3 Salida del sandbox | No hace falta | Es opcional (I02, decisión 1) |
| 3. Política del rol `avisacorte-notificador` | **Pendiente** | |
| 4. Variables `REMITENTE` y `URL_PUBLICA` de la Lambda | **Pendiente** | |
| 5. Cliente de Cognito | Hecho | `/admin` redirige a Cognito con la URL de retorno de `femride`, y Sam entró al panel |
| 6. Certificado | Hecho | `https://cortes.femride-demo.com` responde con un certificado válido |
| 7. Verificar | **Pendiente** | |

Para confirmar el paso 1, Sam corre esto en CloudShell con su usuario administrador. Debe mostrar `cortes.femride-demo.com`:

```bash
ARN="arn:aws:iam::$(aws sts get-caller-identity --query Account --output text):policy/avisacorte-barandas"
aws iam get-policy-version --policy-arn "$ARN" \
  --version-id "$(aws iam get-policy --policy-arn "$ARN" --query Policy.DefaultVersionId --output text)" \
  --query 'PolicyVersion.Document.Statement[?Sid==`DnsSoloBajoElSubdominioDelProyecto`].Condition' --output text
```

Si muestra `demride`, Sam hace el paso 1 de la guía.

Después, Carlos hace los pasos 2.1, 2.2 (solo la identidad), 3, 4 y 7. Son unos 20 minutos, más la espera de DKIM, que suele ser de minutos.

### 1.2 S1-05 / F03-T13: destinatarios verificados (Carlos)

La demo corre en el sandbox de SES, así que solo llegan correos a direcciones verificadas. Las direcciones ya verificadas siguen sirviendo, porque no dependen del dominio.

- Revisa en **SES → Identities** que estén las tres: Sam, Carlos y el profesor. Si falta alguna, sigue la sección 3 de `infra/consola/F03-T13-ses.md`.
- **Avísale al profesor con tiempo:** tiene que abrir el enlace de verificación de AWS en menos de 24 horas.
- Con la identidad del dominio en **Verified** y los tres buzones verificados, se cierran S1-05 y F03-T13 (CA-I02.1 y CA-I02.3).

### 1.3 I04-T08: la Lambda con el código real (Sam)

1. En GitHub, crea la variable `DESPLEGAR_LAMBDA = si`.
2. Fusiona un PR.
3. Comprueba que cambia el `CodeSha256` de `avisacorte-notificador`.

Así la Lambda queda con el código de `main` y no con una versión de prueba.

### 1.4 F03-T14 y F03-T10: recorrido completo en AWS (Sam y Carlos)

Es el ensayo de los puntos 1 a 3 de la demo, con un navegador real y un buzón verificado:

1. Suscribirse a dos barrios en `https://cortes.femride-demo.com` y confirmar desde el correo.
2. En `/admin`, registrar un corte en uno de esos barrios: el aviso debe llegar en menos de 2 minutos.
3. Probar el recordatorio (ver la decisión de abajo).
4. Darse de baja con el enlace del correo.
5. Anotar el resultado en F03-T14 y F03-T10. Con esto se puede cerrar S3-02.

**Decisión pendiente: cómo mostrar el recordatorio en vivo.** El recordatorio sale `HORAS_RECORDATORIO` horas antes del inicio (hoy, 12):

- **Opción A, la de F03-T14:** registrar una revisión de la tarea con `HORAS_RECORDATORIO=1` (parte C de S4-01, paso 4), y volver a 12 después de la demo. Luego, un corte que empiece en 1 hora y 5 minutos manda su recordatorio a los 5 minutos. El pipeline copia las variables de la revisión vigente, así que el cambio se conserva aunque haya despliegues.
- **Opción B, sin cambiar nada:** registrar un corte que empiece en 12 horas y 5 minutos. El recordatorio llega a los 5 minutos. Hay que probarla en F03-T14.

## 2. X-15: latencia y escalado para el punto 4 (Sam y Carlos)

En la prueba de carga (S5-03) el servicio pasó de 1 a 4 tareas, pero tardó unos 7 minutos en subir a 2. El p95 del ALB llegó a 1,3 s, y el criterio de éxito de la demo pide menos de 1 s (CA-04.11, F04-T07). Hay que elegir antes del ensayo:

- tareas de 0,5 vCPU: más costo por hora; cambia I03;
- objetivo de CPU más bajo, por ejemplo 50 %, o enfriamiento más corto: cambia CA-I05.1;
- arrancar la carga unos minutos antes de mostrarla en la demo;
- ajustar CA-04.11.

Mínimo de 2 tareas no sirve, porque ya no se vería el paso desde 1.

Si se cambia la configuración, se repite la corrida de 10 minutos (`tests/carga/README.md`) y se anota el resultado en F04-T07.

## 3. Verificación, ensayo y presentación

- **S4-05** (Sam y Carlos): `/verificar` de F01 a F04 y la demo de punta a punta en el subdominio (hito H2). Sale casi sola después de 1.4.
- **S6-02** (Sam y Carlos): ensayo completo con los "Criterios de éxito de la demo" de `specs/01-producto.md`.
  - Conviene hacerlo a la misma hora que la demo y con los buzones que se van a usar.
  - Antes, revisa que el servicio esté en 1 tarea y la DLQ vacía.
- **S6-01** (Sam y Carlos): la presentación con la plantilla del curso (problema, arquitectura, demo y costos).
  - Si algo falla en vivo, el respaldo está en `evidencia/`: el video y la captura de la prueba de carga.

## 4. Rápidas: conviene hacerlas ya

| ID | Quién | Qué | Por qué ahora |
| --- | --- | --- | --- |
| X-01 | Sam | Confirmar con el profesor que no hace falta un componente de ML | Si hace falta, cambia el alcance a una semana de la entrega |
| S1-01 | Sam | MFA en root y acceso de los usuarios IAM a la facturación (CA-I01.1, CA-I01.7). Además, cambiar la CLI local a tu usuario administrador: hoy usa credenciales de root | S1-04 lo necesita |
| S1-04 | Carlos | Presupuesto de USD 35 en AWS Budgets con alertas al 50, 80 y 100 %, y la etiqueta `proyecto` activada para costos (CA-I01.8, CA-I01.9) | Ya hay ALB y tareas cobrando por hora sin ninguna alerta. No tiene guía todavía |
| S4-01 | Carlos | Puntos 3 a 5 de la sección 7 de `infra/consola/S4-01-c-ecs-y-dns.md`: circuit breaker, retención de logs y etiquetas (CA-I03.11, CA-I03.13, CA-I03.14) | Tres comprobaciones de lectura en CloudShell, y se cierra S4-01 |
| S1-06 | Sam | Confirmar que Carlos es colaborador del repositorio | El repositorio y la protección de `main` ya existen (2026-12-14): seguramente solo falta marcarla |
| X-11 | Carlos | Revisar y aceptar los ajustes a I03: la clave de tokens en base64 y `APP_ENV=prod` explícito | Deja I03 al día con lo desplegado |

## 5. Antes de entregar, aunque no bloquean la demo

- **S4-04** (Sam): logs en JSON hacia stdout, que exige la constitución (sección 5).
  - La configuración por variables y la identidad del ALB en `/admin` ya existen.
  - Ojo con la nota de X-08: el logger `app` propaga a la raíz, así que un handler en la raíz duplicaría cada línea.
- **I04-T10 / S4-03** (Sam y Carlos): prueba de rollback, una vez.
- **S1-10** (Sam y Carlos): decidir sobre el ADR-0004. En la práctica todo se creó en consola y CloudShell, así que lo realista es dejar Terraform como trabajo futuro (CA-I03.1 está postergado).
- **S2-03** (Carlos): explorar DynamoDB y SSM. Ya se hizo en la práctica con S2-04: marcarla o tacharla.
- **S5-04** (Sam): métricas de negocio en los logs. No sirve a ninguno de los cinco puntos: puede quedar para después.
- **X-02** (Sam y Carlos): el nombre definitivo de la app, si va a cambiar en la presentación.

## 6. Después de presentar

- **S6-03** (Carlos), el mismo día:
  - bajar el servicio y el ALB;
  - apagar Container Insights, encendido desde el 2026-12-20, con el comando de "Qué no tocar" en `infra/consola/S5-02-alarmas-y-dashboard.md`;
  - revisar la factura.
- **X-08** y **X-13** (Sam): ajustes menores de F00 y de F05.
