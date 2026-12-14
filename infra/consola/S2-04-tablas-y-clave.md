# S2-04 · Tablas de DynamoDB, clave de tokens y catálogo de barrios

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.2, CA-I03.3, CA-I03.13) y `specs/features/F05-carga-del-catalogo/spec.md` · Tareas: S2-04, F01-T11, F02-T11 y X-10 · Tiempo estimado: 40 minutos

Decisión del 2026-12-14 (Sam): estos recursos se crean en la **consola y CloudShell**, no en Terraform. Son datos: se crean una vez y nunca se destruyen. Por ahora no hace falta el bucket de estado de Terraform (CA-I03.1). Si el grupo acepta el ADR-0004, se traen a Terraform después (sección 6).

## Para qué sirve

- **DynamoDB** es la base de datos de AvisaCorte. Guarda en tres tablas los barrios, las suscripciones y los cortes. Se usa en modo **on-demand**: se paga por lectura y escritura, sin capacidad reservada ni cobro por hora (invariante 4).
- Un **índice secundario global** (GSI) permite buscar por otro campo sin recorrer toda la tabla: `por-email` busca las suscripciones de un correo (para la baja) y `por-mes` los cortes de un mes (para el panel).
- **SSM Parameter Store** guarda la clave que firma los enlaces de confirmación y baja. Es un **SecureString**: se guarda cifrado con KMS, y solo la app y la Lambda lo leen.

Costo: la capa gratuita de DynamoDB cubre el almacenamiento (25 GB) y el volumen del proyecto. Un parámetro estándar de SSM es gratis.

## Antes de empezar

1. Entra con MFA, región **N. Virginia (us-east-1)**.
2. Los nombres de las tablas, claves e índices deben ser **exactamente** los de esta guía: la app y la Lambda los usan tal cual (`specs/02-arquitectura.md`). Un error de mayúsculas rompe todo.

## 1. Tabla `avisacorte-barrios`

1. **DynamoDB → Tables → Create table**.
2. Table name: `avisacorte-barrios`.
3. Partition key: `barrio_id`, tipo **String**. Sin sort key.
4. Table settings: **Customize settings**.
5. Table class: **DynamoDB Standard**. Read/write capacity settings: **On-demand**.
6. Secondary indexes: ninguno.
7. Encryption at rest: **Owned by Amazon DynamoDB** (el valor por defecto, sin costo).
8. **Deletion protection**: activado. Evita borrar los datos por error.
9. Tags: `proyecto` = `avisacorte` y `responsable` = `carlos`.
10. **Create table**.

## 2. Tabla `avisacorte-suscripciones`, con el índice `por-email`

1. **Create table**, nombre `avisacorte-suscripciones`.
2. Partition key: `barrio_id` (**String**). Sort key: `email` (**String**).
3. **Customize settings**, **DynamoDB Standard**, **On-demand**.
4. Secondary indexes → **Create global index**:
   - Partition key: `email` (**String**);
   - Sort key: `barrio_id` (**String**);
   - Index name: `por-email`;
   - Attribute projections: **All**.
5. Encryption por defecto, **Deletion protection** activado y las dos etiquetas.
6. **Create table**.

## 3. Tabla `avisacorte-cortes`, con el índice `por-mes`

1. **Create table**, nombre `avisacorte-cortes`.
2. Partition key: `corte_id` (**String**). Sin sort key.
3. **Customize settings**, **DynamoDB Standard**, **On-demand**.
4. Secondary indexes → **Create global index**:
   - Partition key: `mes` (**String**);
   - Sort key: `inicio` (**String**);
   - Index name: `por-mes`;
   - Attribute projections: **All**.
5. Encryption por defecto, **Deletion protection** activado y las dos etiquetas.
6. **Create table**.

Las tres tablas tardan un minuto en pasar a **Active**.

## 4. Clave de tokens en SSM (CA-I03.3)

La clave se genera y se guarda en un solo comando, sin que aparezca en pantalla ni en ningún archivo. Abre **CloudShell** y corre:

```bash
aws ssm put-parameter \
  --name /avisacorte/clave-tokens \
  --type SecureString \
  --value "$(openssl rand -base64 32)" \
  --description "Clave HMAC de los enlaces de confirmación y baja de AvisaCorte" \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
```

- `openssl rand -base64 32` genera 32 bytes aleatorios y los escribe en base64: 44 caracteres. La app y la Lambda usan ese texto tal cual (contrato "Tokens" de `02-arquitectura.md`).
- Usa la llave de KMS por defecto de SSM (`aws/ssm`), sin costo.
- **No la copies, no la imprimas y no la cambies después.** Si se cambia, dejan de funcionar todos los enlaces de confirmación y baja que ya se enviaron. Si se filtra, avísale a Sam y se rota.

## 5. Cargar el catálogo de barrios (X-10)

**Espera a que Sam confirme que el script de F05 está listo** (spec en revisión el 2026-12-14). Luego, en CloudShell:

```bash
git clone <url-del-repositorio> avisacorte   # o git pull si ya lo tienes
cd avisacorte
python3 scripts/cargar_barrios.py datos/barrios.csv
```

1. El script valida el CSV completo. Si hay un error, dice la fila y no escribe nada.
2. Muestra la región, la tabla y el número de barrios (342) y te pide escribir `cargar`.
3. Al terminar dice cuántos barrios cargó.

Correrlo otra vez es seguro: no duplica nada. Hazlo **antes** de crear el servicio web (S4-01), porque la app lee el catálogo una sola vez al arrancar.

## 6. Verificar

1. **CA-I03.2**: en CloudShell,

   ```bash
   for t in avisacorte-barrios avisacorte-suscripciones avisacorte-cortes; do
     aws dynamodb describe-table --table-name "$t" \
       --query 'Table.{Tabla:TableName,Estado:TableStatus,Modo:BillingModeSummary.BillingMode,Clave:KeySchema,Indices:GlobalSecondaryIndexes[].IndexName,Proteccion:DeletionProtectionEnabled}'
   done
   ```

   Las tres deben estar `ACTIVE`, en `PAY_PER_REQUEST` (on-demand) y con protección contra borrado. `avisacorte-suscripciones` muestra el índice `por-email` y `avisacorte-cortes` el índice `por-mes`.
2. **CA-I03.3**, sin mostrar la clave:

   ```bash
   aws ssm get-parameter --name /avisacorte/clave-tokens --query 'Parameter.Type' --output text
   aws ssm get-parameter --name /avisacorte/clave-tokens --with-decryption \
     --query 'Parameter.Value' --output text | tr -d '\n' | wc -c
   ```

   Debe imprimir `SecureString` y `44`.
3. **CA-05.8**, después del paso 5:

   ```bash
   aws dynamodb scan --table-name avisacorte-barrios --select COUNT --query Count
   ```

   Debe imprimir `342`. (Es un `Scan` hecho a mano y una sola vez; la app nunca hace `Scan` de esta tabla salvo al arrancar, ADR-0006.)
4. **CA-I03.13**: las tres tablas y el parámetro tienen las etiquetas `proyecto` y `responsable`.
5. Marca S2-04 en `ROADMAP.md`, y F01-T11 y F02-T11 en sus `tasks.md`. Avísale a Sam: con esto, la prueba del paso 7 de la guía de F03-T11 ya puede pasar.

## Qué no tocar

- No borres ni vacíes estas tablas: tienen protección contra borrado a propósito. Son el único lugar de los datos.
- No cambies el modo a *Provisioned*: cobra por hora aunque no se use.
- No crees índices con otros nombres ni otras claves: la app los busca por nombre.
- No guardes la clave en el repositorio, en un archivo de CloudShell ni en un chat.
- Nada de Lightsail ni de otras regiones.

## Terraform, si el grupo acepta el ADR-0004

Estos recursos irían en `infra/terraform/datos/` (estado aparte, que nunca se destruye):

- `aws_dynamodb_table.barrios`, `.suscripciones` y `.cortes`, con `billing_mode = "PAY_PER_REQUEST"`, `deletion_protection_enabled = true` y sus bloques `global_secondary_index`;
- el parámetro, **sin** su valor en Terraform, para que la clave no quede en el estado: se declara con `lifecycle { ignore_changes = [value] }` o se deja fuera de Terraform.

Para traer lo creado a mano: `terraform import aws_dynamodb_table.barrios avisacorte-barrios` (igual con las otras dos). El catálogo sigue cargándose con el script de F05, no con Terraform.
