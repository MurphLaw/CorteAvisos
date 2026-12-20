# S3-04 · Repositorio de imágenes `avisacorte-web` en ECR

Para: Carlos · Spec: `specs/infra/I03-plataforma-de-la-app.md` (CA-I03.4, CA-I03.13) · Tarea: S3-04 · Tiempo estimado: 15 minutos

## Para qué sirve

- **ECR** (Elastic Container Registry) guarda las imágenes de Docker de la app. Cada merge a `main` construye una imagen nueva, la sube aquí con el SHA del commit como etiqueta (I04) y ECS la descarga para correr el servicio `web` (S4-01).
- El **escaneo al subir** revisa cada imagen nueva contra una base de vulnerabilidades conocidas.
- La **política de ciclo de vida** borra sola las imágenes viejas y conserva las 10 más recientes, para que el almacenamiento no crezca sin límite.

Costo: unos USD 0,15 al mes por 10 imágenes de unos 150 MB (I04). El repositorio vacío no cuesta nada, y el escaneo básico es gratis.

## Antes de empezar

1. Entra con MFA, en la región **N. Virginia (us-east-1)**.
2. Se crea desde **CloudShell** (el ícono `>_` de la barra de arriba). La consola de ECR movió el escaneo al registro completo de la cuenta, y desde la línea de comandos se configura solo para este repositorio.
3. El nombre debe ser exactamente `avisacorte-web`. El rol de despliegue (S4-02) solo puede subir imágenes a un repositorio con ese nombre.

## 1. Crear el repositorio

```bash
aws ecr create-repository \
  --repository-name avisacorte-web \
  --image-scanning-configuration scanOnPush=true \
  --image-tag-mutability MUTABLE \
  --encryption-configuration encryptionType=AES256 \
  --tags Key=proyecto,Value=avisacorte Key=responsable,Value=carlos
```

- `scanOnPush=true`: escanea cada imagen al subirla (CA-I03.4).
- `MUTABLE`: deja volver a subir una etiqueta que ya existe. Hace falta para relanzar un despliegue fallido del mismo commit y para la imagen `rota` de la prueba de rollback (I04-T10).
- `AES256`: cifrado con la llave administrada por ECR, sin costo. No uses KMS propio.

## 2. Política de ciclo de vida: conservar las 10 más recientes

```bash
cat > /tmp/ciclo-de-vida.json <<'EOF'
{
  "rules": [
    {
      "rulePriority": 1,
      "description": "Conservar las 10 imagenes mas recientes",
      "selection": {
        "tagStatus": "any",
        "countType": "imageCountMoreThan",
        "countNumber": 10
      },
      "action": { "type": "expire" }
    }
  ]
}
EOF
aws ecr put-lifecycle-policy \
  --repository-name avisacorte-web \
  --lifecycle-policy-text file:///tmp/ciclo-de-vida.json
```

`tagStatus: any` cuenta todas las imágenes, con etiqueta o sin ella. ECR aplica la regla una vez al día, no al instante.

## 3. Verificar (CA-I03.4 y CA-I03.13)

1. Configuración del repositorio:

   ```bash
   aws ecr describe-repositories --repository-names avisacorte-web \
     --query 'repositories[0].{Nombre:repositoryName,EscaneoAlSubir:imageScanningConfiguration.scanOnPush,Etiquetas:imageTagMutability,Cifrado:encryptionConfiguration.encryptionType}'
   ```

   Debe mostrar `avisacorte-web`, `true`, `MUTABLE` y `AES256`.
2. Política de ciclo de vida:

   ```bash
   aws ecr get-lifecycle-policy --repository-name avisacorte-web \
     --query lifecyclePolicyText --output text
   ```

   Debe mostrar la regla de `countNumber: 10`.
3. Etiquetas:

   ```bash
   aws ecr list-tags-for-resource --resource-arn \
     "$(aws ecr describe-repositories --repository-names avisacorte-web --query 'repositories[0].repositoryArn' --output text)"
   ```

   Deben aparecer `proyecto` y `responsable`.
4. Escaneo del registro, solo lectura:

   ```bash
   aws ecr get-registry-scanning-configuration --query 'scanningConfiguration.{Tipo:scanType,Reglas:rules}'
   ```

   - Si dice `BASIC` y `Reglas: []`, el escaneo al subir de este repositorio funciona tal cual.
   - Si dice `ENHANCED` o trae reglas, la cuenta tiene una configuración de registro que manda sobre la del repositorio, y puede costar (Amazon Inspector). **No la cambies**: afecta a toda la cuenta. Avísale a Sam.
5. La prueba de verdad llega con la primera imagen (S4-03): `aws ecr describe-image-scan-findings --repository-name avisacorte-web --image-id imageTag=<sha> --query imageScanStatus` debe decir `COMPLETE`.
6. Marca en `ROADMAP.md`, dentro del avance de S3-04, que ECR está hecho, y avísale a Sam.

## Qué no tocar

- No cambies el nombre ni crees otro repositorio para la app: el rol de despliegue solo tiene permiso sobre `avisacorte-web`.
- No cambies la configuración de escaneo del registro ni actives *Enhanced scanning* (Inspector): es de toda la cuenta y cobra.
- No hagas público el repositorio.
- No borres imágenes a mano mientras el servicio `web` esté corriendo: ECS podría necesitar la que está en uso para reiniciar una tarea.
- Nada de Lightsail ni de otras regiones.

## Cómo se verá en Terraform

Si el grupo confirma el ADR-0004, pasa a `infra/terraform/app/`:

- `aws_ecr_repository.web`, con `image_scanning_configuration { scan_on_push = true }`, `image_tag_mutability = "MUTABLE"` y las etiquetas;
- `aws_ecr_lifecycle_policy.web`, con la misma regla en JSON.

Para no recrearlo: `terraform import aws_ecr_repository.web avisacorte-web`.
