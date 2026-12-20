# S3-05 · Certificado HTTPS para `cortes.femride-demo.com` en ACM

Para: Carlos · Spec: `specs/infra/I02-dominio-y-correo.md` (CA-I02.4, CA-I02.6) · Tarea: S3-05 · Tiempo estimado: 15 minutos, más la validación (normalmente menos de 30 minutos)

## Para qué sirve

- **ACM** (AWS Certificate Manager) emite y renueva gratis los certificados que permiten servir la app por HTTPS. El ALB de S4-01 usa este certificado en el puerto 443 (invariante 2).
- La **validación por DNS** le demuestra a ACM que el proyecto controla el subdominio: ACM pide un registro CNAME y lo comprueba. Ese registro se deja para siempre, porque ACM lo usa para renovar el certificado solo.

Costo: USD 0. Los certificados públicos de ACM usados con un ALB son gratis.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**. El certificado tiene que estar en la misma región que el ALB.
2. Tus barandas te dejan crear registros **solo** bajo `cortes.femride-demo.com` (CA-I01.6). El registro de validación cumple esa regla: su nombre termina en `.cortes.femride-demo.com`.

## 1. Solicitar el certificado

1. Abre **Certificate Manager → Request a certificate**.
2. Certificate type: **Request a public certificate** → **Next**.
3. Fully qualified domain name: `cortes.femride-demo.com`. Uno solo: no agregues `*.cortes…` ni el dominio raíz.
4. Si aparece la opción **Allow export**, deja **Disable export**: exportar el certificado cobra y el ALB no lo necesita.
5. Validation method: **DNS validation**.
6. Key algorithm: **RSA 2048**.
7. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
8. **Request**.

## 2. Crear el registro de validación en Route 53

1. En la lista de certificados, abre el de `cortes.femride-demo.com`. Su estado es **Pending validation**.
2. En **Domains**, pulsa **Create records in Route 53**. Debe aparecer marcado solo `cortes.femride-demo.com`, en la zona `femride-demo.com`. Pulsa **Create records**.
3. Espera a que el estado pase a **Issued**. Suele tardar entre 5 y 30 minutos; refresca de vez en cuando.

Si el botón falla por permisos, crea el registro a mano en **Route 53 → Hosted zones → femride-demo.com → Create record**, con el nombre (*CNAME name*) y el valor (*CNAME value*) que muestra ACM. El nombre empieza por `_` y termina en `.cortes.femride-demo.com`. Tipo **CNAME**, TTL 300.

## 3. Verificar (CA-I02.4 y CA-I02.6)

En CloudShell:

```bash
cd ~/avisacorte && git pull
source infra/consola/S4-01-variables.sh
aws acm describe-certificate --certificate-arn "$CERT_ARN" \
  --query 'Certificate.{Dominio:DomainName,Estado:Status,Tipo:Type,Validacion:DomainValidationOptions[0].ValidationMethod,Renovable:RenewalEligibility}'
```

- Debe mostrar `cortes.femride-demo.com`, `ISSUED`, `AMAZON_ISSUED` y `DNS`. `Renovable` dice `INELIGIBLE` hasta que el ALB use el certificado; después pasa a `ELIGIBLE`.
- **CA-I02.6**: en **Route 53 → Hosted zones → femride-demo.com**, el único registro nuevo es el `_….cortes.femride-demo.com` de tipo CNAME. Nada del dominio raíz ni de otros subdominios cambió.
- Marca S3-05 en `ROADMAP.md` y avísale a Sam.

## Qué no tocar

- **No borres el CNAME de validación**: sin él, ACM no puede renovar el certificado y la app deja de abrir por HTTPS cuando vence.
- No pidas certificados para el dominio raíz, para otros subdominios ni con comodín (`*`).
- No crees el certificado en otra región: el ALB solo ve los de us-east-1.
- Nada de Lightsail.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, pasa a `infra/terraform/app/` o a un estado aparte, porque el certificado no debería destruirse con el ALB:

- `aws_acm_certificate.web`, con `domain_name = "cortes.femride-demo.com"` y `validation_method = "DNS"`;
- `aws_route53_record.validacion`, con el CNAME que da el certificado;
- `aws_acm_certificate_validation.web`, que espera a que quede emitido.

Para no recrearlo: `terraform import aws_acm_certificate.web <arn-del-certificado>`.
