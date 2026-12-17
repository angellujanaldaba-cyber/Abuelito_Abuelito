#!/usr/bin/env bash
set -euo pipefail

REGION="us-east-1"
ACCOUNT_ID="455982475279"
TERRAFORM_DIR="$(cd "$(dirname "$0")" && pwd)"
REPOSITORY_ROOT="$(git -C "$TERRAFORM_DIR" rev-parse --show-toplevel 2>/dev/null || pwd)"
REPOSITORY="$(terraform -chdir="$TERRAFORM_DIR" output -raw ecr_repository_url)"
INSTANCE_ID="$(terraform -chdir="$TERRAFORM_DIR" output -raw instance_id)"
CALLER_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"

if [[ "$CALLER_ACCOUNT" != "$ACCOUNT_ID" ]]; then
  echo "AWS CLI apunta a la cuenta $CALLER_ACCOUNT; se esperaba $ACCOUNT_ID." >&2
  exit 1
fi
command -v docker >/dev/null || { echo "Instala e inicia Docker Desktop." >&2; exit 1; }
docker buildx inspect --bootstrap >/dev/null

VERSION="web-$(date -u +%Y%m%d%H%M%S)-$(git -C "$REPOSITORY_ROOT" rev-parse --short HEAD)"
MIGRATOR_TAG="migrator-${VERSION#web-}"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REPOSITORY"
docker buildx build --platform linux/arm64 --target runner --build-arg "APP_VERSION=$VERSION" \
  --tag "$REPOSITORY:$VERSION" --push "$REPOSITORY_ROOT"
docker buildx build --platform linux/arm64 --target migrator \
  --tag "$REPOSITORY:$MIGRATOR_TAG" --push "$REPOSITORY_ROOT"

WEB_DIGEST="$(aws ecr describe-images --region "$REGION" --repository-name abuelito-academic-web \
  --image-ids "imageTag=$VERSION" --query 'imageDetails[0].imageDigest' --output text)"
MIGRATOR_DIGEST="$(aws ecr describe-images --region "$REGION" --repository-name abuelito-academic-web \
  --image-ids "imageTag=$MIGRATOR_TAG" --query 'imageDetails[0].imageDigest' --output text)"
for digest in "$WEB_DIGEST" "$MIGRATOR_DIGEST"; do
  [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]] || { echo "AWS devolvio un digest no valido." >&2; exit 1; }
done

PARAMETERS_FILE="$(mktemp)"
trap 'rm -f "$PARAMETERS_FILE"' EXIT
python3 - "$TERRAFORM_DIR/mp-runtime.sh" "$REPOSITORY@$WEB_DIGEST" "$REPOSITORY@$MIGRATOR_DIGEST" > "$PARAMETERS_FILE" <<'PYTHON'
import json, pathlib, shlex, sys
body = pathlib.Path(sys.argv[1]).read_text()
print(json.dumps({"commands": ["bash -s -- " + shlex.join(sys.argv[2:]) + " <<'REMOTE'\n" + body + "\nREMOTE"]}))
PYTHON
COMMAND_ID="$(aws ssm send-command --region "$REGION" --instance-ids "$INSTANCE_ID" \
  --document-name AWS-RunShellScript --parameters "file://$PARAMETERS_FILE" \
  --query 'Command.CommandId' --output text)"
echo "Despliegue enviado por SSM: $COMMAND_ID"

for attempt in $(seq 1 150); do
  STATUS="$(aws ssm get-command-invocation --region "$REGION" --command-id "$COMMAND_ID" \
    --instance-id "$INSTANCE_ID" --query Status --output text 2>/dev/null || true)"
  case "$STATUS" in
    Success)
      echo "Consulta los detalles en SSM con el identificador anterior."
      echo "URL: $(terraform -chdir="$TERRAFORM_DIR" output -raw app_url)"
      exit 0
      ;;
    Failed|Cancelled|TimedOut|Undeliverable|Terminated)
      echo "Consulta los detalles en SSM con el identificador anterior."
      exit 1
      ;;
  esac
  sleep 5
done
echo "SSM sigue ejecutando. Consulta el comando $COMMAND_ID en Systems Manager > Run Command." >&2
exit 2
