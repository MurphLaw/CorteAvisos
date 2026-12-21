# Pendientes para la demo

Para: Sam y Carlos · Revisado: 2026-12-20 · La demo es en la semana 6 (21–27 dic)

El estado oficial sigue en `ROADMAP.md`: cuando termines algo, márcalo allá.

## Cómo están los cinco puntos de la demo

| Punto (constitución, sección 1) | Estado |
| --- | --- |
| 1. Suscripción con doble confirmación y baja | Listo: probado en AWS (F03-T14) |
| 2. Corte en `/admin` y aviso a los suscriptores | Listo: probado en AWS (F03-T14) |
| 3. Recordatorio 12 horas antes | Listo: probado en AWS (F03-T14) |
| 4. Escalabilidad de 1 a 3 o más tareas | Listo: prueba de carga (S5-03) y X-15 decidida |
| 5. Dashboard de CloudWatch | Listo (S5-02) |

## 1. Hecho (2026-12-20)

- **Correo:** X-14, S1-05 y F03-T13, I04-T08, y F03-T14 y F03-T10. Con ellas se cerró S3-02.
  - El correo de confirmación no llegaba porque la variable `REMITENTE` de la Lambda estaba mal escrita, y SES rechazaba el envío por permisos.
- **Prueba de carga:** X-15 y F04-T07.
- **Demo y presentación:** S4-05 (hito H2), S6-02 y S6-01.
- **Rápidas:** X-01, S1-01, S1-04, el cierre de S4-01, S1-06 y X-11.

Falta anotar dos decisiones:
- qué opción se eligió en X-15 (en `ROADMAP.md` y en F04-T07);
- cómo se muestra el recordatorio en la demo: `HORAS_RECORDATORIO=1`, o un corte que empiece en 12 horas y 5 minutos.

Si la opción de X-15 cambió la configuración (CPU de la tarea u objetivo del autoscaling), hay que actualizar también I03 o CA-I05.1 y las guías de S4-01 y S5-01.

## 2. Antes de entregar, aunque no bloquean la demo

- **S4-04** (Sam): logs en JSON hacia stdout, que exige la constitución (sección 5).
  - La configuración por variables y la identidad del ALB en `/admin` ya existen.
  - Ojo con la nota de X-08: el logger `app` propaga a la raíz, así que un handler en la raíz duplicaría cada línea.
- **I04-T10 / S4-03** (Sam y Carlos): prueba de rollback, una vez.
- **S1-10** (Sam y Carlos): decidir sobre el ADR-0004. En la práctica todo se creó en consola y CloudShell, así que lo realista es dejar Terraform como trabajo futuro (CA-I03.1 está postergado).
- **S2-03** (Carlos): explorar DynamoDB y SSM. Ya se hizo en la práctica con S2-04: marcarla o tacharla.
- **S5-04** (Sam): métricas de negocio en los logs. No sirve a ninguno de los cinco puntos: puede quedar para después.
- **X-02** (Sam y Carlos): el nombre definitivo de la app, si va a cambiar en la presentación.

## 3. Después de presentar

- **S6-03** (Carlos), el mismo día:
  - bajar el servicio y el ALB;
  - apagar Container Insights, encendido desde el 2026-12-20, con el comando de "Qué no tocar" en `infra/consola/S5-02-alarmas-y-dashboard.md`;
  - revisar la factura.
- **X-08** y **X-13** (Sam): ajustes menores de F00 y de F05.
