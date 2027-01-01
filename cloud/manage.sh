#!/bin/sh
# Runs api/manage.py as a one-off task in AWS, for the environment deployed last.
# ./manage.sh import                      registers ../factory/out/devices.csv
# ./manage.sh ota 1.1.0 FILE.bin --percent 5
set -eu
cd "$(dirname "$0")"
out() { terraform output -raw "$1"; }
REGION="$(out region)"
case "${1:-}" in
  import)
    KEY="devices-$(date +%s).csv"
    aws s3 cp --region "$REGION" ../factory/out/devices.csv "s3://$(out ops_bucket)/$KEY"
    set -- import "s3://$(out ops_bucket)/$KEY" ;;
  ota)
    [ $# -ge 5 ] && [ -f "$3" ] || { echo "Usage: ./manage.sh ota VERSION FILE --percent N | --device ID"; exit 1; }
    VERSION="$2" FILE="$3"; shift 3
    aws s3 cp --region "$REGION" "$FILE" "s3://$(out firmware_bucket)/bulb-$VERSION.bin"
    set -- ota "$VERSION" "$(out firmware_url)/bulb-$VERSION.bin" "$@" ;;
  *) sed -n '2,4s/^# //p' "$0"; exit 1 ;;
esac

task() { terraform output -json task | python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
OVERRIDES="$(python3 -c 'import json,sys
print(json.dumps({"containerOverrides": [{"name": "api", "command": ["python", "manage.py", *sys.argv[1:]]}]}))' "$@")"
ARN="$(aws ecs run-task --region "$REGION" --cluster "$(task cluster)" --task-definition "$(task definition)" \
  --launch-type FARGATE --network-configuration "$(task network)" --overrides "$OVERRIDES" \
  --query 'tasks[0].taskArn' --output text)"
case "$ARN" in arn:*) ;; *) echo "AWS did not start the task"; exit 1 ;; esac
echo "Running, please wait..."
aws ecs wait tasks-stopped --region "$REGION" --cluster "$(task cluster)" --tasks "$ARN"
aws logs get-log-events --region "$REGION" --log-group-name "$(out log_group)" \
  --log-stream-name "api/api/${ARN##*/}" --query 'events[].message' --output text
CODE="$(aws ecs describe-tasks --region "$REGION" --cluster "$(task cluster)" --tasks "$ARN" \
  --query 'tasks[0].containers[0].exitCode' --output text)"
[ "$CODE" = 0 ] || { echo "Failed with exit code $CODE"; exit 1; }
