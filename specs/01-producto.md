# Producto: AvisaCorte

## Problema

EMCALI anuncia con frecuencia suspensiones programadas de agua y energía por prensa y redes sociales. Cada persona tiene que revisar si su barrio está en la lista; si no se entera, no almacena agua ni se prepara. No existe un aviso personalizado por barrio.

## Usuarios

| Usuario | Qué necesita |
| --- | --- |
| Ciudadano | Enterarse a tiempo de los cortes de su barrio (o de varios: casa, trabajo, familia) sin revisar noticias. |
| Administrador | Registrar en minutos cada corte anunciado y que el aviso salga solo. En el prototipo son Sam y Carlos. |

## Historias de usuario

| ID | Historia | Feature |
| --- | --- | --- |
| HU-01 | Como ciudadano, quiero suscribirme con mi correo a uno o varios barrios para recibir avisos de cortes. | F01 |
| HU-02 | Como ciudadano, quiero confirmar mi suscripción desde mi correo para que nadie me inscriba sin permiso. | F01 |
| HU-03 | Como ciudadano, quiero darme de baja con un clic desde cualquier aviso. | F01 |
| HU-04 | Como administrador, quiero iniciar sesión en un panel protegido. | F02 |
| HU-05 | Como administrador, quiero registrar un corte con servicio, barrios, horario y fuente. | F02 |
| HU-06 | Como administrador, quiero editar o cancelar un corte ya registrado. | F02 |
| HU-07 | Como ciudadano suscrito, quiero recibir un aviso cuando se registra un corte en mi barrio. | F03 |
| HU-08 | Como ciudadano suscrito, quiero un recordatorio 12 horas antes del corte. | F03 |
| HU-09 | Como ciudadano suscrito, quiero saber si un corte se cancela. | F03 |
| HU-10 | Como visitante, quiero ver los próximos cortes y filtrarlos por barrio sin registrarme. | F04 |

## Glosario (lenguaje del dominio)

| Término | Significado | En código |
| --- | --- | --- |
| Barrio | Unidad geográfica a la que alguien se suscribe. Pertenece a una comuna. | `barrio`, `barrio_id` (slug) |
| Comuna | Agrupación oficial de barrios de Cali. | `comuna` |
| Corte | Suspensión programada de un servicio en uno o varios barrios, con inicio y fin. | `corte`, `corte_id` |
| Servicio | Lo que se suspende: `agua` o `energia`. | `servicio` |
| Suscripción | Par barrio–correo con estado `pendiente` o `confirmada`. | `suscripcion` |
| Aviso | Correo que sale al registrar un corte. | mensaje `aviso` |
| Recordatorio | Correo que sale 12 h antes del inicio de un corte. | mensaje `recordatorio` |
| Cancelación | Correo que sale cuando se cancela un corte. | mensaje `cancelacion` |
| Fuente | Enlace al anuncio original (EMCALI, prensa). | `fuente_url` |

## Criterios de éxito de la demo

1. Un correo de prueba se suscribe a dos barrios, confirma y aparece como suscriptor confirmado.
2. El administrador registra un corte en uno de esos barrios y el aviso llega en menos de 2 minutos.
3. Un corte registrado con inicio cercano (configurable para la demo) dispara su recordatorio.
4. Durante una prueba de carga, el dashboard muestra el servicio pasando de 1 a 3 o más tareas, y la latencia p95 se mantiene bajo 1 segundo.
5. El enlace de baja elimina la suscripción.

## Fuera de alcance

Ver la constitución, sección 2.
