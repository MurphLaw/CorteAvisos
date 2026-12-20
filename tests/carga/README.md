# Prueba de carga (S5-03)

Spec: `specs/infra/I05-observabilidad-y-escala.md` (CA-I05.5). Con la misma corrida se verifica F04-T07 (CA-04.11: p95 del ALB bajo 1 s en `GET /` y `GET /cortes`).

Cada usuario simulado (`Vecino`) abre `GET /`, toma los barrios del formulario y luego alterna `GET /` (1 de cada 3 veces) y `GET /cortes?barrio=<barrio al azar>` (2 de cada 3). Espera entre 1 y 3 segundos entre páginas. No se suscribe, no entra a `/admin` y no encola correos.

- `locustfile.py`: los usuarios.
- `formulario.py`: lee los barrios de la página. Lo prueba `tests/test_carga.py`.
- `locust.conf`: la corrida de la demo, con 50 usuarios, 5 nuevos por segundo, durante 10 minutos, contra `https://cortes.femride-demo.com`.

Locust no es dependencia del proyecto: `uv run --with locust` lo instala solo para la corrida. Todos los comandos se corren desde la raíz del repositorio.

## Antes de correrla

1. S5-01 y S5-02 están hechas. El servicio `web` tiene **1** tarea en ejecución: si hubo otra prueba hace poco, espera a que baje.
2. Abre en el navegador:
   - **CloudWatch → Dashboards → avisacorte**, con rango de 30 minutos y actualización automática cada 10 s.
   - **ECS → avisacorte → web → Events**: ahí aparece cada tarea nueva.
3. Para el video de respaldo, empieza a grabar la pantalla antes de arrancar. En Windows sirve **Win + Alt + R** (Xbox Game Bar) u OBS.

## Corrida con la interfaz web (para el video)

```bash
uv run --with locust locust --config tests/carga/locust.conf
```

Abre `http://localhost:8089`. Los valores ya vienen llenos: pulsa **Start**. La pestaña **Charts** muestra las peticiones por segundo, los tiempos de respuesta y los usuarios. Locust se detiene solo a los 10 minutos.

## Corrida sin interfaz (para dejar los números)

```bash
uv run --with locust locust --config tests/carga/locust.conf --headless --csv carga --html carga.html
```

Deja `carga_stats.csv` y `carga.html` en la raíz del repositorio. No los subas al repositorio: copia los números a F04-T07.

## Qué se espera ver

- **Tareas en ejecución** (dashboard o Events): pasan de 1 a 3 o más. El autoscaling necesita 3 minutos seguidos sobre el 60 % de CPU para subir, y cada tarea tarda 1 o 2 minutos en arrancar. La subida suele verse entre los minutos 4 y 7.
- **Latencia p95 del ALB** (dashboard): es la que cuenta para CA-04.11, porque mide el tiempo dentro de AWS. Los tiempos de Locust incluyen el viaje por internet desde tu casa y salen más altos.
- **Errores 5xx**: ninguno, o muy pocos mientras arrancan las tareas nuevas.
- Al terminar, el servicio baja solo a 1 tarea en unos 15 a 20 minutos.

Si a los 10 minutos no pasó de 1 o 2 tareas, repite con más usuarios (`-u 100`) y anótalo en la bitácora.

## Después

1. Toma una captura del dashboard con el rango de la corrida.
2. En `specs/features/F04-consulta-publica/tasks.md` (F04-T07), anota:
   - el p95 máximo del ALB;
   - el número máximo de tareas;
   - si hubo errores 5xx.
3. El video va en `evidencia/`. El repositorio es público: antes de subirlo, desenfoca el ID de la cuenta, que la consola de AWS muestra arriba a la derecha.
4. Marca S5-03 en `ROADMAP.md`.

Costo: cada tarea extra cuesta unos USD 0,01 por hora mientras existe. Las lecturas de DynamoDB de 10 minutos de carga cuestan centavos.
