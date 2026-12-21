# I01 · Cuenta, accesos y control de costos

Estado: Borrador · Responsable: Sam (root) y Carlos · Semana 1

## Para qué sirve

Da a Carlos acceso propio a la cuenta con permisos para construir AvisaCorte, sin poner en riesgo el proyecto de Lightsail que ya vive en la misma cuenta, y deja alertas de gasto desde el primer día.

## Criterios de aceptación

- **CA-I01.1** La cuenta root tiene MFA y no se usa para el trabajo diario.
- **CA-I01.2** Existe el usuario IAM `carlos` en el grupo `avisacorte-infra`, con acceso a la consola, MFA activado y contraseña cambiada en el primer ingreso. Ver `infra/iam/README.md`.
- **CA-I01.3** Sin MFA, Carlos solo puede configurar su MFA y cambiar su contraseña.
- **CA-I01.4** Carlos no puede ver ni modificar recursos de Lightsail, ni crear recursos fuera de `us-east-1` (salvo servicios globales).
- **CA-I01.5** Carlos puede crear roles de IAM solo en la ruta `/avisacorte/` y solo con el límite de permisos `avisacorte-limite-permisos`.
- **CA-I01.6** Carlos solo puede cambiar registros DNS bajo `cortes.femride-demo.com` en la zona de Route 53.
- **CA-I01.7** El acceso de usuarios IAM a la facturación está activado (lo hace root), y Carlos puede ver Budgets y Cost Explorer.
- **CA-I01.8** Existe un presupuesto de AWS Budgets de USD 35, filtrado por la etiqueta `proyecto=avisacorte`, con alertas por correo a Sam y Carlos al 50 %, 80 % y 100 %.
- **CA-I01.9** La etiqueta `proyecto` está activada como etiqueta de asignación de costos.

## Estado (2026-12-20)

- Cumplidos según Sam: CA-I01.1 y CA-I01.7 (S1-01), y CA-I01.8 y CA-I01.9 (S1-04). CA-I01.6 se comprobó en la práctica: Carlos creó los registros de `cortes.femride-demo.com`.
- Sin revisar aquí: CA-I01.2 a CA-I01.5, que se cumplen desde la creación del usuario de Carlos (S1-02 y S1-03).

## Cómo se verifica

Carlos intenta, con su usuario, abrir la consola de Lightsail (debe fallar), crear una tabla de DynamoDB en `us-east-2` (debe fallar) y crear un registro `prueba.femride-demo.com` (debe fallar). Luego crea y borra un registro TXT `prueba.cortes.femride-demo.com` (debe funcionar).
