# I04 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **I04-T01** · Sam · CA-I04.12 · Pruebas del `Dockerfile` en `tests/test_entrega.py` (`USER` sin root, `--proxy-headers` y `--forwarded-allow-ips`). Luego el `Dockerfile` y una comprobación de que `docker compose up` sigue sirviendo `/health` y el recorrido de suscripción. Cierra X-06. Hecho: `docker compose` con la imagen nueva corre como `uid=10001(app)`; `/health` 200, suscripción 202, correo de confirmación en el log y enlace 200. Las URLs en `https` detrás del ALB se comprueban en I04-T09
- [x] **I04-T02** · Sam · CA-I04.8 · Pruebas de `scripts/empaquetar_lambda.py`:
  - `notificador/handler.py` en la raíz;
  - solo archivos `.py`, sin `__pycache__`;
  - `notificador.handler` se importa desde el zip;
  - dos corridas dan el mismo zip.

  Luego el script, y `dist/` en `.gitignore`. Cierra la parte de empaquetado de X-07. Hecho: `python -m scripts.empaquetar_lambda` escribe `dist/notificador.zip` con los 10 módulos; dos corridas dan el mismo SHA-256
- [x] **I04-T03** · Sam · CA-I04.1, CA-I04.2, CA-I04.11 · Pruebas de `ci.yml` y de los workflows en general (sin llaves, acciones fijadas por SHA). Luego `.github/workflows/ci.yml` con los trabajos `pruebas` e `imagen`. Verificación: abrir un PR y verlo en verde. Hacer una vez un PR con un error de `ruff` y verlo en rojo. Hecho: `ci.yml` con acciones fijadas por SHA (`actions/checkout` v7.0.1 y `astral-sh/setup-uv` v10.4.2), 9 pruebas nuevas en `tests/test_entrega.py`, y la suite y ruff en verde también en Linux (612 pruebas en un contenedor). Verificado en GitHub: el PR #1 (`prueba-ci`, con un error de ruff) quedó en rojo en `pruebas` y en verde en `imagen`, y se cerró sin fusionar; el PR que marca esta tarea es el PR en verde, y la regla de `main` no lo deja fusionar sin los dos checks
- [x] **I04-T04** · Sam · CA-I04.6, CA-I04.7, CA-I04.8 · Pruebas de `deploy.yml`:
  - disparadores;
  - permisos;
  - `concurrency`;
  - región;
  - condición `vars.DESPLEGAR_LAMBDA`;
  - `needs`.

  Luego `deploy.yml` con los trabajos `pruebas` y `lambda`: zip, `update-function-code` y `wait function-updated-v2`. Verificación: con un merge a `main` y sin variables, el workflow termina en verde con `lambda` omitido. Hecho: `deploy.yml` con `pruebas` (llama a `ci.yml`) y `lambda` (`configure-aws-credentials` v6.3.2 fijada por SHA), 9 pruebas nuevas en `tests/test_entrega.py`. Verificado en GitHub: las corridas de 754ad05 y cf63196 terminaron en verde, con `pruebas` e `imagen` aprobados y `lambda` (y `web`, desde cf63196) omitidos
- [x] **I04-T05** · Sam · CA-I04.9, CA-I04.10 · Pruebas de `scripts/desplegar_web.py`: `nueva_definicion` y `esperar_despliegue` con un cliente falso. Luego el script y el trabajo `web` en `deploy.yml`, apagado hasta que `DESPLEGAR_WEB = si`. Hecho: 13 pruebas del script (una con moto, que valida que `register_task_definition` acepta la copia) y 4 del trabajo `web`; la revisión copia las etiquetas de la vigente, lo que agregó `ecs:TagResource` a CA-I04.5; `mask-aws-account-id: true` en los dos trabajos que entran a AWS. La prueba contra ECS real es I04-T09
- [x] **I04-T06** · Sam · CA-I04.3 · Proteger `main` (Settings → Branches): exigir los checks `pruebas` e `imagen`, sin push directo. Va después del primer PR de I04-T03, porque los checks aparecen cuando ya corrieron una vez. Parte de S1-06. Hecho: regla del repositorio sobre `main` que exige PR, los checks `pruebas` e `imagen` (GitHub Actions), y prohíbe borrar la rama y el force push; verificado con la API pública de reglas

- [x] **I04-T07** · Carlos · (infra) · CA-I04.4, CA-I04.5 · Proveedor OIDC `token.actions.githubusercontent.com` y rol `avisacorte-despliegue` en `/avisacorte/`, con el límite de permisos → S4-02. Pasos: `infra/consola/S4-02-rol-despliegue.md`; políticas en `infra/iam/politicas/avisacorte-despliegue-*.json` (16 acciones, todas dentro del límite e iguales a la tabla de CA-I04.5). Carlos confirma antes los nombres de los roles de la tarea web. Hecho (2026-12-14): proveedor y rol creados; nombres de los roles web confirmados; el `sub` lleva los ID de GitHub (decisión 5). Verificado en GitHub: desde `main` la acción asume el rol y `update-function-code` llega a Lambda (`ResourceNotFoundException`, no `AccessDenied`, porque la función aún no existe) con la cuenta enmascarada; desde otra rama falla en las credenciales. CA-I04.4 y CA-I04.5 aprobados por Carlos
- [x] **I04-T08** · Sam · CA-I04.7, CA-I04.8 · Cargar el secreto `ROL_DESPLIEGUE_ARN` (el ARN que entrega Carlos) y la variable `DESPLEGAR_LAMBDA = si`. Avance (2026-12-14): secreto cargado; la variable se puso solo para las pruebas de I04-T07 y se borró, porque la Lambda aún no existe. Falta: con la Lambda creada (F03-T11), volver a poner la variable, fusionar un PR y comprobar que `CodeSha256` de `avisacorte-notificador` cambia y que un mensaje de prueba se procesa, como en F03-T14
- [x] **I04-T09** · Sam · CA-I04.9 · `DESPLEGAR_WEB = si`. Fusionar un PR y comprobar que el servicio corre la revisión nueva y que `GET /health` responde 200 en el subdominio → S4-03. Hecha el 2026-12-20: el pipeline subió la imagen, Carlos creó el servicio con ella (S4-01, parte C) y la ejecución siguiente de `deploy` terminó en verde (verificado por Sam)
- [ ] **I04-T10** · Sam y Carlos · CA-I04.10 · Prueba de rollback, una vez:
  1. Carlos sube a ECR una imagen `avisacorte-web:rota` cuyo contenedor termina al arrancar.
  2. Corre `scripts/desplegar_web.py --imagen …:rota` desde CloudShell.
  3. Comprueba que el circuit breaker vuelve a la revisión anterior, que el script termina con error y que `/health` sigue en 200.

  → S4-03

Bloqueos:

- I04-T08 necesita I04-T07 (S4-02) y la Lambda de F03-T11, que a su vez necesita F03-T12.
- I04-T09 necesita ECR (S3-04) y el ALB, el clúster y el servicio (S4-01). El pipeline solo actualiza un servicio que ya existe: la primera vez, con `DESPLEGAR_WEB = si`, sube la imagen y falla en "Desplegar en el servicio web". Con esa imagen, Carlos crea la definición de tarea y el servicio (`infra/consola/S4-01-c-ecs-y-dns.md`, paso 1), y después Sam relanza el pipeline.
- I04-T10 necesita I04-T09.
