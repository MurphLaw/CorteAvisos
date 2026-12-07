# ADR-0002 · DynamoDB on-demand, no RDS

Estado: Aceptada · Fecha: 2026-11-16 · Decide: Sam, Carlos

## Contexto

La app guarda barrios, suscripciones y cortes. La consulta crítica es "suscriptores confirmados de un barrio". La Lambda debe leer datos sin estar dentro de una VPC.

## Decisión

Tres tablas de DynamoDB en modo on-demand, con el diseño de `specs/02-arquitectura.md`.

## Alternativas descartadas

- RDS PostgreSQL: costo fijo por hora y obliga a red privada, lo que para la Lambda implicaría NAT Gateway o endpoints de VPC.

## Consecuencias

- Costo de centavos al volumen del prototipo.
- Las consultas se diseñan por clave e índice; un `Scan` en código de producción es un error. Única excepción: el catálogo de barrios, una vez por proceso (ADR-0006, pendiente del visto bueno de Carlos en X-11).
