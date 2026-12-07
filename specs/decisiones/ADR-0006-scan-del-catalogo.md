# ADR-0006 · Scan del catálogo de barrios, una vez por proceso

Estado: Aceptada por Sam (2026-12-06); falta el visto bueno de Carlos · Fecha: 2026-12-06 · Decide: Sam, Carlos

## Contexto

ADR-0002 declara error cualquier `Scan` en código de producción. F01 necesita el catálogo completo de barrios para mostrar el formulario (CA-01.13) y validar las suscripciones (CA-01.2). `avisacorte-barrios` tiene clave `barrio_id` y ningún índice, así que la única forma de leer todos los barrios es un `Scan`. El catálogo tiene unos 342 ítems (menos de 1 MB) y casi nunca cambia.

## Decisión

Se permite un `Scan` paginado de `avisacorte-barrios`, y solo de esa tabla, una vez por proceso. Vive en `Catalogo._leer` (`app/catalogo.py`). El resultado queda en memoria (CA-01.14). La regla de ADR-0002 sigue valiendo para las demás tablas.

## Alternativas descartadas

- Índice con una partición constante (por ejemplo, `todos = "1"`): permite un `Query`, pero agrega un atributo artificial y un índice que cuestan más y no aportan nada con 342 ítems leídos una vez.
- Leer el catálogo de `datos/barrios.csv` empaquetado en la imagen: evita DynamoDB, pero deja dos fuentes de verdad (la tabla, que usará la Lambda, y el archivo) y obliga a desplegar para cambiar un barrio.
- `GetItem` por barrio: sirve para validar, pero no para listar el formulario.

## Consecuencias

- Un `Scan` de pocas unidades de lectura por tarea al arrancar. El costo es despreciable.
- Si se recarga la tabla con el servicio corriendo, cada tarea ve el cambio al reiniciar.
- `/verificar` trata `Catalogo._leer` como la única excepción a la regla de ADR-0002.
- `specs/02-arquitectura.md` registra el `Scan` en la sección del catálogo.
