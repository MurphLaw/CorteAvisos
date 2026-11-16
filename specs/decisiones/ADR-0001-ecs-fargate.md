# ADR-0001 · Servicio web en ECS Fargate, no en la VM de Lightsail

Estado: Aceptada · Fecha: 2026-11-16 · Decide: Sam, Carlos

## Contexto

La cuenta ya tiene una VM de Lightsail con otro proyecto de la maestría. El curso evalúa una arquitectura escalable, y el Taller 3 usa contenedores y ECS como guía.

## Decisión

El servicio web corre como contenedor en ECS Fargate detrás de un ALB, con autoscaling de 1 a 4 tareas.

## Alternativas descartadas

- VM de Lightsail existente: comparte CPU y memoria con otro proyecto, no escala sola y un fallo afectaría a ambos.
- Lightsail Container Service: sin autoscaling automático.
- EKS: cobra el plano de control y es excesivo para una sola app.

## Consecuencias

- Costo fijo de unos USD 37 al mes con todo encendido; por eso el servicio solo existe desde la semana 4.
- Demuestra autoscaling y despliegue sin cortes, como pide la guía del Taller 3.
