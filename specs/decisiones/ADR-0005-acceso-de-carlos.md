# ADR-0005 · Acceso de Carlos: PowerUserAccess con barandas

Estado: Aceptada · Fecha: 2026-11-16 · Decide: Sam

## Contexto

La cuenta de AWS es de Sam y aloja también un proyecto en Lightsail. Carlos administra la infraestructura de AvisaCorte y debe poder explorar los servicios para aprender, sin poder dañar lo que no es del proyecto ni escalar privilegios.

## Decisión

Usuario IAM `carlos` en el grupo `avisacorte-infra` con:

1. `PowerUserAccess` (administrado por AWS): acceso amplio a servicios, sin gestión de usuarios ni grupos.
2. `IAMUserChangePassword` (administrado por AWS).
3. `avisacorte-mfa-obligatorio`: sin MFA solo puede configurar su MFA.
4. `avisacorte-roles-con-limite`: crear y administrar roles solo en `/avisacorte/` con el límite de permisos `avisacorte-limite-permisos`, y pasarlos solo a ECS, Lambda y Scheduler.
5. `avisacorte-barandas`: niega Lightsail, regiones distintas de `us-east-1`, cambios DNS fuera de `cortes.`, gestión de dominios, NAT Gateway, RDS, instancias EC2 que no sean pequeñas y borrar el rastro de CloudTrail.

Archivos y pasos en `infra/iam/`.

## Alternativas descartadas

- `AdministratorAccess`: permite tocar Lightsail, IAM de usuarios y facturación.
- Política de mínimo privilegio servicio por servicio: más segura, pero frágil y lenta de ajustar en un proyecto de 6 semanas donde el objetivo es aprender.
- IAM Identity Center: recomendado para varias cuentas o personas; para una sola cuenta y dos personas, un usuario IAM con MFA es suficiente.

## Consecuencias

- Carlos puede crear recursos con costo dentro de `us-east-1`. Las alertas de Budgets y las negaciones de la baranda acotan el riesgo.
- Al terminar el curso, Sam desactiva el acceso de Carlos o borra el usuario.
