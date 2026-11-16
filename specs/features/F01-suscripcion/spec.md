# F01 · Suscripción, confirmación y baja

Estado: Borrador · Responsable: Sam · Historias: HU-01, HU-02, HU-03

## Para qué sirve

Permite que una persona reciba avisos solo de los barrios que le importan, con su consentimiento explícito (doble confirmación) y con salida fácil. Cubre el punto 1 del objetivo final.

## Alcance

- Dentro: formulario en `GET /`, `POST /api/suscripciones`, correo de confirmación (vía cola), `GET /confirmar`, `GET /baja`.
- Fuera: cuentas de usuario, preferencias por servicio (agua o energía), cambio de correo.

## Criterios de aceptación

- **CA-01.1** Dado un correo válido y de 1 a 5 barrios del catálogo, cuando se envía el formulario, entonces se guarda un par barrio–correo con estado `pendiente` por cada barrio, se encola un mensaje `confirmacion` con el correo y los barrios, y la respuesta es 202 con "Revisa tu correo".
- **CA-01.2** Dado un correo con formato inválido, ningún barrio, más de 5 barrios o un barrio que no está en el catálogo, cuando se envía, entonces la respuesta es 422 con el motivo, y no se guarda ni se encola nada.
- **CA-01.3** Dado un par barrio–correo ya `confirmada`, cuando se vuelve a suscribir, entonces el par no se duplica ni vuelve a `pendiente`, y la respuesta es la misma de CA-01.1, para no revelar si el correo ya existía.
- **CA-01.4** Dado un token de confirmación válido y emitido hace menos de 48 h, cuando se abre `/confirmar?token=…`, entonces todos los pares de ese correo incluidos en el token pasan a `confirmada` y se muestra una página de éxito.
- **CA-01.5** Dado un token alterado o vencido, cuando se abre `/confirmar` o `/baja`, entonces no cambia nada y se muestra una página que explica que el enlace no es válido.
- **CA-01.6** Dado un token de baja válido, cuando se abre `/baja?token=…`, entonces se eliminan todos los pares de ese correo y se muestra una confirmación. El token de baja no vence.
- **CA-01.7** En ningún log aparece un correo completo: se registra enmascarado (`a***@ejemplo.com`).

## Reglas y validaciones

- Los tokens se firman con la clave de SSM (`PARAM_CLAVE_TOKENS`) e incluyen el propósito (`confirmar` o `baja`), el correo y, para confirmar, los barrios.
- El correo se guarda en minúsculas y sin espacios.
- Los barrios se eligen de una lista; el formulario no acepta texto libre.

## Dependencias

- Infraestructura: tablas `avisacorte-barrios` y `avisacorte-suscripciones`, cola `avisacorte-avisos`, parámetro de SSM (I03).
- F03 envía el correo de confirmación.
- Catálogo de barrios cargado (tarea S1-08 de la hoja de ruta).

## Preguntas abiertas

- [NECESITA ACLARACIÓN] ¿El límite de 5 barrios por envío es suficiente para la demo?
- [NECESITA ACLARACIÓN] ¿Fuente oficial del catálogo de barrios y comunas de Cali?
