# F06 · Plan técnico

Spec: `spec.md` (estado: Aprobada) · Fecha: 2026-12-20

## Enfoque

Todo el estilo vive en el `<style>` de `base.html`, con variables de color en `:root` y `color-scheme: dark`. Así no hace falta servir archivos estáticos ni montar rutas nuevas, y la página no depende de otros dominios. Las plantillas solo cambian donde el diseño necesita un contenedor:
- la cabecera;
- el ancho del panel;
- la caja de la tabla.

El marcado que las pruebas comprueban no cambia. El selector de fecha y hora es una mejora progresiva: el HTML sigue enviando `datetime-local`, y un script corto en `_formulario_corte.html` lo reemplaza por una fecha, una hora y unos minutos que escriben en el mismo campo. Por eso el servidor y CA-02.7 no cambian.

## Cambios por módulo

| Módulo o archivo | Cambio | Criterios que atiende |
| --- | --- | --- |
| `app/plantillas/base.html` | `<meta name="color-scheme">`, variables de color, estilos de todas las piezas, cabecera con marca y bloque `ancho` para `main` | CA-06.1, CA-06.2, CA-06.3, CA-06.5 |
| `app/plantillas/admin.html` | `main` ancho y la tabla dentro de `<div class="tabla">` | CA-06.5 |
| `app/plantillas/admin_corte.html` | `main` ancho | CA-06.5 |
| `app/plantillas/_barrios.html` | Contenedor `comunas` para el mosaico; `open` en las comunas con barrios marcados | CA-06.6 |
| `app/plantillas/_formulario_corte.html` | `data-selector-fecha-hora` en `inicio` y `fin`, y el script del selector | CA-06.4 |
| `tests/test_aspecto.py` | Pruebas de CA-06.1 a CA-06.4 y CA-06.6 | Todos |

## Contratos usados

Ninguno cambia. El formulario de cortes sigue enviando `inicio` y `fin` como `AAAA-MM-DDTHH:MM` (F02, `specs/02-arquitectura.md`).

## Infraestructura necesaria

Ninguna.

## Pruebas

- **CA-06.1 y CA-06.2:** se recorren las páginas públicas y las de `/admin` con la app contra moto, como en F01 y F02. Cada una debe tener el `meta` y el `<style>`, y ningún `src=` ni `href=` de hoja de estilo que apunte a otro dominio.
- **CA-06.3:** la prueba lee las variables de `:root` en `base.html` y calcula el contraste WCAG de cada par texto–fondo.
- **CA-06.4:** el formulario nuevo y el de edición tienen los dos campos `datetime-local` con el atributo y el script. El comportamiento del script se verifica a mano (F06-T04).
- **CA-06.5:** a mano (F06-T04).

## Riesgos

- Cambiar plantillas antes de la demo. Lo mitigan las pruebas de F01 a F04, que siguen comprobando el marcado y los textos, y la verificación en el navegador de F06-T04 antes de fusionar.
