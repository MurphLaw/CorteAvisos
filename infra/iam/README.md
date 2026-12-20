# Acceso de Carlos a AWS

Carlos administra la infraestructura de AvisaCorte con un usuario IAM propio. Tiene acceso amplio para aprender los servicios, pero no puede tocar el proyecto de Lightsail, salir de `us-east-1`, cambiar el DNS fuera de `cortes.`, escalar sus propios permisos ni crear recursos caros fuera del plan. Decisión y alternativas: `specs/decisiones/ADR-0005-acceso-de-carlos.md`. Criterios: `specs/infra/I01-cuenta-y-accesos.md`.

## Qué recibe el grupo `avisacorte-infra`

| Política | Tipo | Para qué |
| --- | --- | --- |
| `PowerUserAccess` | Administrada por AWS | Acceso a todos los servicios, sin gestión de usuarios ni grupos |
| `IAMUserChangePassword` | Administrada por AWS | Cambiar su propia contraseña |
| `avisacorte-mfa-obligatorio` | Propia | Sin MFA solo puede configurar su MFA y cambiar la contraseña |
| `avisacorte-roles-con-limite` | Propia | Crear roles solo en `/avisacorte/` y con el límite de permisos; pasarlos solo a ECS, Lambda y Scheduler; crear el proveedor OIDC de GitHub |
| `avisacorte-barandas` | Propia | Niega Lightsail, otras regiones, cambios DNS fuera de `cortes.`, gestión de dominios, NAT Gateway, RDS, EC2 grandes y apagar CloudTrail |

`avisacorte-limite-permisos` no se adjunta al grupo. Es el límite que llevan todos los roles de la app y del despliegue: aunque un rol tuviera una política más amplia, nunca podrá salir de DynamoDB, SQS, SES, CloudWatch, ECR, ECS, Scheduler, Lambda y la lectura de SSM, en `us-east-1`.

## Pasos de Sam (una vez)

1. Con la cuenta root: confirma que tiene MFA, y en *Account → IAM user and role access to Billing information* activa el acceso, para que Carlos vea Budgets y Cost Explorer.
2. Deja de usar root para el día a día. Si aún no lo tienes, crea tu propio usuario administrador con MFA.
3. Abre AWS CloudShell en `us-east-1`, clona el repositorio y ejecuta:

   ```bash
   SUBDOMINIO=cortes.demride-demo.com bash infra/iam/crear-usuario-carlos.sh
   ```

   La primera línea de la salida dice qué subdominio quedó permitido. Si lo corriste antes con otro valor, vuelve a correrlo con este: actualiza la política `avisacorte-barandas` y no cambia la contraseña de Carlos.

4. Entrega a Carlos, por un canal privado, la URL de ingreso y la contraseña temporal que imprime el script.

## Pasos de Carlos (primer ingreso)

1. Entra por la URL de ingreso, cambia la contraseña y activa el MFA en *IAM → Security credentials* (app de autenticación). Hasta que lo actives, todo lo demás estará negado.
2. Cierra sesión y vuelve a entrar con MFA.
3. Comprueba las barandas (criterio CA-I01 de I01):
   - Abrir la consola de Lightsail: debe negarse.
   - Crear una tabla de DynamoDB en `us-east-2`: debe negarse.
   - Crear un registro TXT `prueba.demride-demo.com` en Route 53: debe negarse.
   - Crear y luego borrar un registro TXT `prueba.cortes.demride-demo.com`: debe funcionar.
4. Marca S1-03 en `ROADMAP.md`.

## Línea de comandos

- La forma más simple es AWS CloudShell, que usa la sesión de la consola (con MFA) y no necesita llaves.
- Para Terraform desde el computador de Carlos: crear una llave de acceso propia y obtener credenciales temporales con MFA antes de trabajar:

  ```bash
  aws sts get-session-token --serial-number arn:aws:iam::<cuenta>:mfa/<dispositivo> --token-code <código>
  ```

  Sin ese paso, la política de MFA niega cualquier llamada.
- Desde la semana 4, el despliegue usa el rol OIDC de GitHub (I04): nadie necesita llaves para desplegar.

## Al terminar el curso

Sam quita a Carlos del grupo y borra su usuario, o como mínimo desactiva su contraseña y sus llaves.
