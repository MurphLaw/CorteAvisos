# S2-04 · Tablas de DynamoDB, clave de tokens y catálogo de barrios

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.2, CA-I03.3, CA-I03.13) y `specs/features/F05-carga-del-catalogo/spec.md` · Tareas: S2-04, F01-T11, F02-T11, X-10 y F05-T07 · Tiempo estimado: 40 minutos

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

## 5. Cargar el catálogo de barrios (X-10, F05-T07)

La tabla `avisacorte-barrios` queda vacía al crearla. Sin barrios, el formulario de suscripción y el panel de cortes salen vacíos. Este paso carga los 342 barrios y sectores de `datos/barrios.csv` con un script de Sam, `scripts/cargar_barrios.py`. El script valida el archivo completo, muestra lo que va a hacer, te pide confirmar y escribe. Nunca crea, cambia ni borra tablas.

Hazlo **antes** de crear el servicio web (S4-01): la app lee el catálogo una sola vez al arrancar. Si lo cargas después, avísale a Sam para forzar un despliegue nuevo.

1. Comprueba en **DynamoDB → Tables** que `avisacorte-barrios` está en **Active** (paso 1).
2. Abre **CloudShell** (el ícono `>_` arriba, con la región en us-east-1). Es una terminal dentro de la consola que usa tu sesión con MFA: no necesitas llaves.
3. Trae el repositorio. Es público, así que se clona sin credenciales de GitHub. Para saber si ya lo tienes en CloudShell (por ejemplo, de F03-T12 o S4-02), corre `ls`: si aparece la carpeta `avisacorte`, ya lo tienes.
   - **Si no lo tienes**, clónalo. La URL está en la página del repositorio en GitHub, en el botón verde **Code → HTTPS**, y termina en `.git`:

     ```bash
     git clone <url-del-repositorio> avisacorte
     cd avisacorte
     ```

   - **Si ya lo tienes**, entra a la carpeta y trae los cambios nuevos, que incluyen el script:

     ```bash
     cd avisacorte
     git pull
     ```

4. Comprueba Python y boto3 (boto3 es la biblioteca de AWS para Python, y CloudShell la trae instalada):

   ```bash
   python3 --version
   python3 -c "import boto3; print(boto3.__version__)"
   ```

   Anota la versión de Python en F05-T07. Debe ser 3.9 o superior. Si el segundo comando dice `No module named 'boto3'`, instálala con `pip3 install --user boto3` y avísale a Sam: el script supone que viene instalada.
5. Corre el script desde la carpeta `avisacorte`:

   ```bash
   python3 scripts/cargar_barrios.py datos/barrios.csv
   ```

6. El script muestra `Región: us-east-1`, `Tabla: avisacorte-barrios` y `CSV: datos/barrios.csv (342 barrios)`. Si todo cuadra, escribe `cargar` y presiona Enter. Cualquier otra respuesta cancela sin escribir nada.
7. Al terminar dice `Cargados 342 barrios en avisacorte-barrios (us-east-1)`. Tarda unos segundos.

Correrlo otra vez es seguro: cada barrio se escribe por su `barrio_id`, así que no se duplica nada.

Si el script termina con otro mensaje:

| Mensaje | Qué pasó | Qué hacer |
| --- | --- | --- |
| `La tabla avisacorte-barrios no existe en us-east-1. Créala primero (S2-04…)` | No hay ninguna tabla con ese nombre en us-east-1 | Revisa el paso 1: el nombre exacto, con minúsculas y guion, y la región us-east-1 |
| `datos/barrios.csv: Fila N: …` o `datos/barrios.csv: El encabezado debe ser …` | El CSV tiene un error; no se escribió nada | No edites el CSV a mano. Avísale a Sam con el mensaje |
| `Cancelado: no se escribió nada.` | No escribiste `cargar` | Corre el script otra vez |
| `Faltaron N de 342 barrios por escribir…` | DynamoDB limitó el ritmo y parte quedó sin escribir | Espera un minuto y corre el script otra vez |
| Un texto largo cuya última línea contiene `(ResourceNotFoundException)` y `BatchWriteItem` | La tabla existe, pero todavía se está creando (estado **Creating**); no se escribió nada | Espera a que esté en **Active** (punto 1 de esta sección) y corre el script otra vez |
| Un texto largo cuya última línea contiene `(AccessDeniedException)` u otro código de error entre paréntesis | Falta un permiso o la sesión expiró | Cierra CloudShell, ábrelo otra vez y corre el script. Si sigue, avísale a Sam con la última línea, sin el número de cuenta (ver abajo) |

Cuando AWS rechaza una operación, el script termina con varias líneas de detalle técnico. Lo importante es la última, que se ve así:

```text
botocore.exceptions.ClientError: An error occurred (AccessDeniedException) when calling the DescribeTable operation: User: arn:aws:iam::<cuenta>:user/<usuario> is not authorized to perform: dynamodb:DescribeTable on resource: arn:aws:dynamodb:us-east-1:<cuenta>:table/avisacorte-barrios …
```

- El **código del error** va entre paréntesis, después de `An error occurred`.
- La **operación** que falló va después de `when calling the`: `DescribeTable` (consultar la tabla) o `BatchWriteItem` (escribir los barrios).
- El **número de cuenta** son 12 dígitos seguidos, y aparece dentro de cada texto que empieza por `arn:aws:`: por ejemplo, en `arn:aws:iam::<cuenta>:user/…` o en `arn:aws:dynamodb:us-east-1:<cuenta>:table/…`. Puede salir más de una vez. Antes de pegar la línea en un chat, cámbialo por `<cuenta>` en todos los lugares.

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
5. Marca S2-04 en `ROADMAP.md`, y F01-T11, F02-T11 y F05-T07 en sus `tasks.md`. En F05-T07 anota el resultado del paso 6.3 y la versión de Python. Avísale a Sam: con esto, la prueba del paso 7 de la guía de F03-T11 ya puede pasar.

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
