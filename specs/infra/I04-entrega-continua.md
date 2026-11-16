# I04 · Entrega continua

Estado: Borrador · Responsable: Sam (workflows), Carlos (rol OIDC) · Semanas 2 y 4

## Para qué sirve

Cada merge a `main` despliega solo, sin cortar el servicio, y si la versión nueva falla vuelve a la anterior. Es la parte del Taller 3 que se implementa: nuevas versiones sin apagones.

## Criterios de aceptación

- **CA-I04.1** (semana 2) `ci.yml` corre `ruff` y `pytest` en cada pull request, sin credenciales de AWS (moto).
- **CA-I04.2** (semana 4) Existe el proveedor OIDC `token.actions.githubusercontent.com` y el rol `avisacorte-despliegue`, que solo confía en la rama `main` del repositorio del proyecto.
- **CA-I04.3** El rol de despliegue puede subir imágenes a `avisacorte-web`, registrar task definitions, actualizar el servicio `web`, actualizar el código de `avisacorte-notificador` y pasar los roles de `/avisacorte/`, y nada más.
- **CA-I04.4** `deploy.yml`, en cada push a `main`: construye la imagen, la etiqueta con el SHA del commit, la sube a ECR, genera una revisión de la task definition, actualiza el servicio y espera a que se estabilice; luego actualiza la Lambda.
- **CA-I04.5** Un despliegue con una imagen cuyo `/health` falla termina en rollback automático a la revisión anterior (se prueba una vez en la semana 4).
- **CA-I04.6** GitHub no guarda llaves de AWS: solo el ARN del rol como variable del repositorio.
