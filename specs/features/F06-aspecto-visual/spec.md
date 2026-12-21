# F06 · Aspecto visual oscuro y selector de fecha y hora

Estado: Aprobada (pedido de Sam, 2026-12-20; el texto se revisa en el PR) · Responsable: Sam · Historias: HU-01, HU-05, HU-10 (presentación) · Tarea: S6-04

## Para qué sirve

La web se ve como un prototipo sin estilos, y en la demo (punto 2 del objetivo final y la presentación, S6-01) la ve todo el curso. F06 le da un aspecto oscuro y contemporáneo, igual en todas las páginas. Además, en el panel `/admin` cambia los campos de inicio y fin por un selector de fecha y hora que funciona igual en todos los navegadores.

Decisión de Sam (2026-12-20): se hace antes de la demo, aunque la constitución deja para después el trabajo que no sirve a los cinco puntos. El riesgo es bajo porque solo cambian las plantillas: no cambian rutas, contratos ni la lógica.

## Alcance

- Dentro:
  - estilos de todas las páginas de `app/plantillas/`, públicas y de `/admin`;
  - el selector de fecha y hora del formulario de cortes.
- Fuera:
  - un tema claro o un botón para cambiar de tema;
  - logotipo e identidad de marca;
  - el formato de los correos, que son de texto (F03);
  - cambios de textos, rutas o validaciones.

## Criterios de aceptación

- **CA-06.1** Dada cualquier página de la app (inicio, consulta por barrio, confirmación, baja, páginas de error y `/admin`), cuando se abre, entonces:
  - el HTML declara el esquema oscuro: `<meta name="color-scheme" content="dark">`;
  - los estilos usan las variables de color de `base.html`.

  Así los controles nativos del navegador (casillas, listas y calendario) también se ven oscuros.
- **CA-06.2** Dada cualquier página de la app, cuando se abre, entonces no carga recursos externos: ni hojas de estilo, ni scripts, ni fuentes de otros dominios. Los estilos van en `base.html` y la tipografía es la del sistema.
- **CA-06.3** Dados los colores de texto de `base.html` (texto, texto secundario, enlaces, errores y el texto de los botones), cuando se mide su contraste contra el fondo sobre el que se usan, entonces cada par cumple al menos 4,5:1 (WCAG 2.1 AA).
- **CA-06.4** Dado el formulario de cortes de `/admin` (nuevo y edición), cuando se abre, entonces:
  - `inicio` y `fin` siguen siendo campos `datetime-local` con el mismo nombre y el mismo formato que exige CA-02.7: `2026-12-10T08:00`, en hora de Colombia;
  - cada uno lleva el atributo `data-selector-fecha-hora`, y la página incluye el script que lo convierte.

  Con JavaScript, cada campo se muestra como una fecha con calendario, una hora (de 00 a 23) y unos minutos (de 5 en 5). Al cambiar cualquiera de los tres, se escribe `AAAA-MM-DDTHH:MM` en el campo original. Al editar un corte, el selector muestra la fecha y la hora guardadas, aunque los minutos no sean múltiplo de 5. Sin JavaScript queda el campo nativo.

  **Verificación mixta:** el HTML se prueba de forma automática. Que el selector funcione se verifica a mano en un navegador: registrar y editar un corte (F06-T04).
- **CA-06.5** Dada una pantalla angosta de 360 px, cuando se abren el inicio y `/admin`, entonces:
  - nada se sale de la pantalla;
  - la tabla de cortes se desplaza de lado dentro de su caja;
  - los barrios se leen en una columna.

  **Verificación manual** con las herramientas del navegador (F06-T04).
- **CA-06.6** Dado el formulario de edición de un corte, cuando se abre, entonces las comunas que tienen barrios marcados empiezan abiertas y las demás cerradas, para que se vea qué está elegido. En las páginas sin barrios marcados todas empiezan cerradas. Las comunas se muestran como un mosaico, y la que se abre ocupa todo el ancho.

## Reglas y validaciones

- No cambian los textos, la estructura que las pruebas de F01 a F04 ya comprueban, ni el contrato del formulario de cortes. En particular no cambian:
  - `<form id="suscripcion">`;
  - las casillas `name="barrios"`;
  - `<article class="corte" id="corte-…">`;
  - el `<meta name="referrer">`.
- Sin frameworks de CSS ni de JavaScript.
- El selector de fecha y hora no valida: las validaciones siguen en el servidor (CA-02.4 a CA-02.7).

## Dependencias

- Infraestructura: ninguna. Se despliega con el pipeline de siempre (I04).
- Otras features: F01, F02 y F04, cuyas plantillas cambian de estilo.

## Preguntas abiertas

- Ninguna.
