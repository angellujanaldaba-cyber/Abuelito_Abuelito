#!/bin/bash
set -euo pipefail
umask 077
for attempt in $(seq 1 60); do
  if test -s /etc/abuelito/runtime.env; then break; fi
  sleep 5
done
test -s /etc/abuelito/runtime.env || { echo "Revisa cloud-init en EC2" >&2; exit 1; }
helper=/usr/local/bin/abuelito-deploy
dir=$(mktemp -d /run/abuelito.XXXXXX)
trap 'rm -rf "$dir"' EXIT
aws secretsmanager get-secret-value --region us-east-1 --secret-id abuelito/academic/mercadopago --query SecretString --output text |
  jq -er '
    if (.MP_ACCESS_TOKEN | test("\\A[!-~]+\\z"))
      and (.MP_WEBHOOK_SECRET | test("\\A[!-~]+\\z"))
      and (.MP_SELLER_ID | test("^[0-9]+$"))
    then "MP_MODE=production\nMP_ACCESS_TOKEN=\(.MP_ACCESS_TOKEN)\nMP_WEBHOOK_SECRET=\(.MP_WEBHOOK_SECRET)\nMP_SELLER_ID=\(.MP_SELLER_ID)"
    else error("Configuración de Mercado Pago inválida") end' > "$dir/mp.env"
# Solo el servidor web recibe los secretos de pago.
sed "/--publish 127.0.0.1:3000:3000 /s|--env-file /etc/abuelito/runtime.env|& --env-file $dir/mp.env|" "$helper" > "$dir/deploy"
grep -Fq -- "--env-file $dir/mp.env" "$dir/deploy"
bash "$dir/deploy" "$1" "$2"
