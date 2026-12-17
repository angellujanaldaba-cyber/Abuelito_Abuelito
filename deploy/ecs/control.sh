#!/usr/bin/env bash
set -euo pipefail
stack=Abuelito-ecs-dev
account=455982475279
domain=dev.miguelinfra.com
repo=abuelito-ecs-dev
registry=$account.dkr.ecr.us-east-1.amazonaws.com
execution=arn:aws:iam::$account:role/abuelito-ecs-dev-cfn
cert=arn:aws:acm:us-east-1:$account:certificate/552e84af-4d44-4367-8424-3eb8c9934557
tmp="${RUNNER_TEMP:?}"
[[ $AWS_REGION == us-east-1 && $GITHUB_REF == refs/heads/main ]]
[[ $(aws sts get-caller-identity --query Account --output text) == "$account" ]]
cf() { aws cloudformation "$@" --stack-name "$stack"; }
state() {
  if cf describe-stacks > "$tmp/state" 2>"$tmp/error"; then
    jq -er '.Stacks[0].StackStatus' "$tmp/state"
  elif grep -q 'does not exist' "$tmp/error"; then
    echo ABSENT
  else
    cat "$tmp/error" >&2
    return 1
  fi
}
output() { jq -r --arg key "$1" '.Stacks[0].Outputs[]? | select(.OutputKey==$key).OutputValue' "$tmp/state"; }
emit() { echo "$1=$2" >> "$GITHUB_OUTPUT"; }
inventory() { cf list-stack-resources --query 'StackResourceSummaries[].[LogicalResourceId,PhysicalResourceId,ResourceType]' --output json | jq -cS 'sort'; }
build_image() {
  local target=$1 tag="$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$1"
  docker buildx build --platform linux/arm64 --target "$target" --build-arg "APP_VERSION=$GITHUB_SHA" --push -t "$registry/$repo:$tag" .
  aws ecr describe-images --repository-name "$repo" --image-ids imageTag="$tag" --query 'imageDetails[0].imageDigest' --output text > "$tmp/$target"
}
status=$(state)
echo "Stack $stack ($status) commit $GITHUB_SHA operación $OP"
case "$1:$OP" in
  inspect:*)
    if [[ $status != ABSENT ]]; then
      emit alb "$(output AlbDns)"
      emit stack_id "$(jq -r '.Stacks[0].StackId' "$tmp/state")"
      inventory | jq .
      emit checksum "$(inventory | sha256sum | cut -d' ' -f1)"
    elif [[ $OP == destruir ]]; then
      echo 'Stack ausente'; exit 1
    fi
    if [[ $OP == crear || $OP == plan ]]; then
      [[ $(aws acm describe-certificate --certificate-arn "$cert" --query Certificate.Status --output text) == ISSUED ]]
      case $status in ABSENT|CREATE_COMPLETE|UPDATE_COMPLETE|UPDATE_ROLLBACK_COMPLETE|REVIEW_IN_PROGRESS) ;; *) exit 1;; esac
    fi
    ;;
  prepare:plan|prepare:crear)
    export WEB_DIGEST MIG_DIGEST
    if [[ $OP == crear ]]; then
      aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"
      build_image runner
      build_image migrator
      WEB_DIGEST=$(cat "$tmp/runner")
      MIG_DIGEST=$(cat "$tmp/migrator")
      echo "web $WEB_DIGEST migrator $MIG_DIGEST"
      sha256sum prisma/migrations/*/migration.sql
    else
      echo 'Vista preliminar local con digests de muestra. El cambio exacto se revisa en crear.'
      WEB_DIGEST=$(printf 'sha256:%064d' 1)
      MIG_DIGEST=$(printf 'sha256:%064d' 2)
    fi
    python3 deploy/ecs/stack.py > "$tmp/template.json"
    if [[ $OP == plan ]]; then
      if [[ $status == ABSENT || $status == REVIEW_IN_PROGRESS ]]; then
        echo '{"Resources":{}}' > "$tmp/current"
      else
        cf get-template --template-stage Original | jq '.TemplateBody | if type=="string" then fromjson else . end' > "$tmp/current"
      fi
      jq -r --slurpfile current "$tmp/current" '
        $current[0].Resources as $old | .Resources as $new |
        (($old|keys)+($new|keys)|unique)[] as $k |
        select($old[$k] != $new[$k]) |
        [(if $old[$k]==null then "ADD" elif $new[$k]==null then "REMOVE" else "CHANGE" end),
         $k, ($new[$k].Type // $old[$k].Type)] | @tsv' "$tmp/template.json"
      exit 0
    fi
    kind=UPDATE
    if [[ $status == ABSENT || $status == REVIEW_IN_PROGRESS ]]; then kind=CREATE; fi
    name=ecs-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT
    cf create-change-set --change-set-name "$name" --change-set-type "$kind" --role-arn "$execution" --capabilities CAPABILITY_IAM --template-body "file://$tmp/template.json"
    cf wait change-set-create-complete --change-set-name "$name"
    cf describe-change-set --change-set-name "$name" > "$tmp/changes"
    jq '.Changes[].ResourceChange | {LogicalResourceId,ResourceType,Action,Replacement}' "$tmp/changes"
    jq -e 'all(.Changes[].ResourceChange; .Action=="Add" or (.Action=="Modify" and .Replacement=="False"))' "$tmp/changes"
    emit changeset "$(jq -r .ChangeSetId "$tmp/changes")"
    emit kind "$kind"
    ;;
  execute:crear)
    [[ $CHANGESET == arn:aws:cloudformation:us-east-1:455982475279:changeSet/ecs-"$GITHUB_RUN_ID"-* ]]
    [[ ${KIND:?} == CREATE || $KIND == UPDATE ]]
    cf execute-change-set --change-set-name "$CHANGESET"
    case "$KIND" in CREATE) cf wait stack-create-complete ;; UPDATE) cf wait stack-update-complete ;; *) exit 1;; esac
    status=$(state)
    alb=$(output AlbDns)
    [[ $alb =~ ^abuelito-ecs-dev-[0-9]+\.us-east-1\.elb\.amazonaws\.com$ ]]
    echo "DB $(output DatabaseTarget) commit $GITHUB_SHA. Prueba manual pendiente."
    for path in health version; do
      curl -fsS --max-time 30 --retry 5 --connect-to "$domain:443:$alb:443" "https://$domain/api/$path" > "$tmp/$path"
    done
    jq -e '.status=="ok"' "$tmp/health"
    jq -e --arg sha "$GITHUB_SHA" '.version==$sha' "$tmp/version"
    emit alb "$alb"
    ;;
  execute:destruir)
    [[ $status != ABSENT && $(jq -r '.Stacks[0].StackId' "$tmp/state") == "$STACK_ID" ]]
    [[ $(inventory | sha256sum | cut -d' ' -f1) == "$CHECKSUM" ]]
    aws cloudformation delete-stack --stack-name "$STACK_ID"
    aws cloudformation wait stack-delete-complete --stack-name "$STACK_ID"
    ;;
  *) exit 1 ;;
esac
