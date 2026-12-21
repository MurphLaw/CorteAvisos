# F06 · Tareas

Cada tarea cabe en una sesión corta, nombra los criterios que atiende y termina con pruebas pasando. El orden importa: primero las pruebas del criterio.

- [x] **F06-T01** · Sam · CA-06.1, CA-06.2 · Tema oscuro en `base.html` (`color-scheme`, variables y estilos) sin recursos externos, con las pruebas de todas las páginas
- [x] **F06-T02** · Sam · CA-06.3 · Prueba de contraste que lee las variables de color de `base.html`
- [x] **F06-T03** · Sam · CA-06.4 · Selector de fecha y hora en `_formulario_corte.html`, mejora progresiva sobre `datetime-local`
- [x] **F06-T05** · Sam · CA-06.6 · Comunas en mosaico; las que tienen barrios marcados empiezan abiertas en la edición
- [ ] **F06-T04** · Sam · CA-06.4, CA-06.5 · Verificación manual en el navegador:
  - registrar y editar un corte con el selector;
  - el formulario sin JavaScript;
  - el inicio y `/admin` a 360 px.

  Anotar el resultado aquí.

Vista previa (2026-12-20, Chrome sin interfaz, páginas generadas con moto y el catálogo real):
- inicio y panel a 1280 px y a 360 px;
- el selector muestra 08:00 y 18:00 en la edición;
- la tabla se desplaza dentro de su caja.

Falta F06-T04, la prueba con clics de Sam.

Bloqueos:

- Ninguno. F06-T04 se puede hacer con `docker compose up` o en AWS después de desplegar.
