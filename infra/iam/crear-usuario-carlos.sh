#!/usr/bin/env bash
# Crea el grupo avisacorte-infra, sus políticas y el usuario IAM de Carlos (ADR-0005).
#
# Ejecútalo como Sam, con permisos de administrador, nunca con el usuario de Carlos.
# AWS CloudShell en us-east-1 sirve: ya tiene la CLI configurada con tu sesión.
#
# Uso:
#   SUBDOMINIO=cortes.femride-demo.com bash infra/iam/crear-usuario-carlos.sh
#   SUBDOMINIO=cortes.femride-demo.com USUARIO=carlos bash infra/iam/crear-usuario-carlos.sh
#
# Es idempotente: si algo ya existe, lo actualiza o lo deja como está.
set -euo pipefail

: "${SUBDOMINIO:?Define SUBDOMINIO, por ejemplo: SUBDOMINIO=cortes.femride-demo.com}"
USUARIO="${USUARIO:-carlos}"
GRUPO="avisacorte-infra"
DIR="$(cd "$(dirname "$0")" && pwd)"
CUENTA="$(aws sts get-caller-identity --query Account --output text)"
# Route 53 compara nombres en minúsculas y sin punto final.
SUBDOMINIO="$(printf '%s' "$SUBDOMINIO" | tr '[:upper:]' '[:lower:]' | sed 's/\.$//')"

render() {
  sed -e "s/__CUENTA__/${CUENTA}/g" -e "s/__SUBDOMINIO__/${SUBDOMINIO}/g" "$1"
}

crear_o_actualizar_politica() {
  local nombre="$1" archivo="$2"
  local arn="arn:aws:iam::${CUENTA}:policy/${nombre}"
  local documento
  documento="$(render "$archivo")"

  if aws iam get-policy --policy-arn "$arn" >/dev/null 2>&1; then
    # Una política admite 5 versiones: si ya hay 5, se borra la más antigua que no esté activa.
    local versiones
    versiones="$(aws iam list-policy-versions --policy-arn "$arn" \
      --query 'Versions[?IsDefaultVersion==`false`].VersionId' --output text)"
    if [[ "$(wc -w <<<"$versiones")" -ge 4 ]]; then
      local mas_antigua
      mas_antigua="$(aws iam list-policy-versions --policy-arn "$arn" \
        --query 'sort_by(Versions[?IsDefaultVersion==`false`], &CreateDate)[0].VersionId' --output text)"
      aws iam delete-policy-version --policy-arn "$arn" --version-id "$mas_antigua"
    fi
    aws iam create-policy-version --policy-arn "$arn" --policy-document "$documento" --set-as-default >/dev/null
    echo "Política actualizada: ${nombre}"
  else
    aws iam create-policy --policy-name "$nombre" --policy-document "$documento" \
      --description "AvisaCorte: ver infra/iam/README.md" \
      --tags Key=proyecto,Value=avisacorte Key=responsable,Value=sam >/dev/null
    echo "Política creada: ${nombre}"
  fi
}

echo "Cuenta: ${CUENTA} · Subdominio permitido en Route 53: ${SUBDOMINIO} · Usuario: ${USUARIO}"

# 1. Políticas propias. El límite de permisos va primero porque las otras lo nombran.
crear_o_actualizar_politica avisacorte-limite-permisos "$DIR/politicas/avisacorte-limite-permisos.json"
crear_o_actualizar_politica avisacorte-barandas        "$DIR/politicas/avisacorte-barandas.json"
crear_o_actualizar_politica avisacorte-roles-con-limite "$DIR/politicas/avisacorte-roles-con-limite.json"
crear_o_actualizar_politica avisacorte-mfa-obligatorio "$DIR/politicas/avisacorte-mfa-obligatorio.json"

# 2. Grupo con sus políticas. El límite de permisos no se adjunta al grupo: lo usan los roles de la app.
if ! aws iam get-group --group-name "$GRUPO" >/dev/null 2>&1; then
  aws iam create-group --group-name "$GRUPO" >/dev/null
  echo "Grupo creado: ${GRUPO}"
fi
for arn in \
  "arn:aws:iam::aws:policy/PowerUserAccess" \
  "arn:aws:iam::aws:policy/IAMUserChangePassword" \
  "arn:aws:iam::${CUENTA}:policy/avisacorte-barandas" \
  "arn:aws:iam::${CUENTA}:policy/avisacorte-roles-con-limite" \
  "arn:aws:iam::${CUENTA}:policy/avisacorte-mfa-obligatorio"; do
  aws iam attach-group-policy --group-name "$GRUPO" --policy-arn "$arn"
done
echo "Políticas adjuntas al grupo ${GRUPO}."

# 3. Usuario con acceso a la consola y contraseña temporal.
if ! aws iam get-user --user-name "$USUARIO" >/dev/null 2>&1; then
  aws iam create-user --user-name "$USUARIO" \
    --tags Key=proyecto,Value=avisacorte Key=rol,Value=administracion-aws >/dev/null
  CLAVE="$(openssl rand -base64 18 | tr -d '/+=')-Av1"
  aws iam create-login-profile --user-name "$USUARIO" --password "$CLAVE" --password-reset-required >/dev/null
  echo
  echo "Contraseña temporal de ${USUARIO}: ${CLAVE}"
  echo "Entrégala por un canal privado. AWS pedirá cambiarla en el primer ingreso."
else
  echo "El usuario ${USUARIO} ya existía; no se cambió su contraseña."
fi
aws iam add-user-to-group --group-name "$GRUPO" --user-name "$USUARIO"

echo
echo "Listo. Página de ingreso para ${USUARIO}: https://${CUENTA}.signin.aws.amazon.com/console"
echo "Siguiente paso de Carlos: activar MFA (sin MFA no podrá hacer nada más) y seguir infra/iam/README.md."
