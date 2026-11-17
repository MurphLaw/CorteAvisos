# F00 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F00-T01** · Sam · CA-00.1 · Prueba que lee `pyproject.toml`; luego `uv init` con Python 3.12, dependencias, configuración de ruff y pytest, `conftest.py` con credenciales falsas y paquetes vacíos `app/` y `lambda/notificador/`
- [x] **F00-T02** · Sam · CA-00.2, CA-00.3 · Pruebas de `Settings`; luego `app/config.py` con los valores por defecto locales y el validador de `prod`
- [x] **F00-T03** · Sam · CA-04.3, CA-00.4 · Pruebas de `/health` sin AWS y de `create_app()` en local; luego `app/main.py` y `app/rutas/salud.py`
- [x] **F00-T04** · Sam · CA-00.7 · Pruebas de los endpoints de los clientes; luego `app/aws.py`
- [x] **F00-T05** · Sam · CA-00.5, CA-00.6 · Pruebas del puerto de horarios (selección por `APP_ENV` y horario en moto); luego `app/horarios.py` y su conexión en `create_app()`
- [x] **F00-T06** · Sam · CA-00.8 · Prueba con AST que impide crear un cliente de SES en `app/`
- [x] **F00-T07** · Sam · CA-00.9 · Prueba de creación de tablas e índices; luego la parte de tablas de `scripts/local/inicializar.py`
- [x] **F00-T08** · Sam · CA-00.10, CA-00.11 · Pruebas de carga y validación del CSV con `tests/datos/barrios_muestra.csv`; luego la carga en el script
- [x] **F00-T09** · Sam · CA-00.13 · Pruebas del `handler` (lote vacío y tipo sin manejador); luego `lambda/notificador/handler.py`
- [x] **F00-T10** · Sam · CA-00.14 · Pruebas de los adaptadores de correo con moto; luego `lambda/notificador/correo.py`
- [x] **F00-T11** · Sam · CA-00.15 · Prueba de `una_vuelta` con moto; luego `lambda/notificador/local.py`
- [x] **F00-T12** · Sam · CA-00.12 · `Dockerfile`, `docker-compose.yml`, `infra/local/elasticmq.conf` y procedimiento en `README.md`; ejecutar la verificación manual y anotar el resultado aquí

Correcciones tras el primer `/verificar` (decisión 5 de la spec):

- [x] **F00-T13** · Sam · CA-00.15 · `notificador-local` elige el correo con `correo_desde_entorno()` al arrancar y lo deja en `handler.CORREO`; prueba de que es `CorreoLocal`
- [x] **F00-T14** · Sam · CA-00.5 · La app configura su log a nivel INFO en `create_app()`; prueba sin `caplog`
- [x] **F00-T15** · Sam · CA-00.16 · Desactivar `/docs`, `/redoc` y `/openapi.json`; prueba de 404
- [x] **F00-T16** · Sam · CA-00.17 · Guardia de imports de `lambda/notificador/`
- [x] **F00-T17** · Sam · CA-00.1, CA-00.11, CA-00.14 · Arreglos menores:
  - renombrar la prueba de CA-00.1;
  - cambiar un correo de prueba de dominio real por uno de dominio reservado (`x.example`);
  - probar el código de salida del script con un CSV inválido;
  - poner al día el plan y el README.

No hay tareas de Carlos: F00 no usa recursos de AWS.

Verificación manual de F00-T12 (2026-11-16, Docker 28.5.1, con `BARRIOS_CSV=tests/datos/barrios_muestra.csv`):

1. `GET http://localhost:8080/health` → 200 `{"estado":"ok"}`.
2. Tablas `avisacorte-barrios`, `avisacorte-cortes` y `avisacorte-suscripciones` en DynamoDB Local; 3 barrios cargados. El primer intento de `inicializar` falló porque DynamoDB Local aún no aceptaba conexiones; el reintento de compose lo resolvió.
3. Colas `avisacorte-avisos` y `avisacorte-avisos-dlq` en ElasticMQ.
4. Un mensaje `aviso` encolado a mano aparece en el log de `notificador-local` ("tipo sin manejador"); tras 3 recepciones (~75 s) pasa a la DLQ.

Segunda corrida (2026-11-16, con el `datos/barrios.csv` real y el contrato ampliado, decisión 4 de la spec): `inicializar` cargó 342 barrios con sus cinco campos (por ejemplo `san-fernando-viejo` → `1910`, comuna `19`, `barrio`); `/health` 200; tablas y colas presentes; `notificador-local` procesó el mensaje de prueba.

Tercera corrida (2026-11-16, tras F00-T13 a F00-T17, con la muestra): `/health` 200; `/docs` y `/openapi.json` 404 (CA-00.16); `notificador-local` arranca con "Escuchando … con correo CorreoLocal" (CA-00.15).

Bloqueos: ninguno.
