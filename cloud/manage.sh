#!/bin/sh
# Runs a setup command as a one-off task in AWS, for the environment deployed last.
# ./manage.sh invite boss@example.com            prints a link for the first factory admin
# ./manage.sh ota 1.1.0 FILE.bin --percent 5     offers a firmware update
set -eu
cd "$(dirname "$0")"
out() { terraform output -raw "$1"; }
case "${1:-}" in
  invite) [ $# = 2 ] || { echo "Usage: ./manage.sh invite EMAIL"; exit 1; }
    APP=factory ;;
  ota) [ $# -ge 5 ] && [ -f "$3" ] || { echo "Usage: ./manage.sh ota VERSION FILE --percent N | --device ID"; exit 1; }
    APP=customer VERSION="$2" FILE="$3"; shift 3
    aws s3 cp --region "$(out region)" "$FILE" "s3://$(out firmware_bucket)/bulb-$VERSION.bin"
    set -- ota "$VERSION" "$(out firmware_url)/bulb-$VERSION.bin" "$@" ;;
  *) sed -n '3,4s/^# //p' "$0"; exit 1 ;;
esac

NAME="$(out name)" REGION="$(out region)"
OVERRIDES="$(python3 -c 'import json,sys
print(json.dumps({"containerOverrides": [{"name": "app", "command": ["python", "manage.py", *sys.argv[1:]]}]}))' "$@")"
ARN="$(aws ecs run-task --region "$REGION" --cluster "$NAME" --task-definition "$NAME-$APP" \
  --launch-type FARGATE --network-configuration "$(out network)" --overrides "$OVERRIDES" \
  --query 'tasks[0].taskArn' --output text)"
case "$ARN" in arn:*) ;; *) echo "AWS did not start the task"; exit 1 ;; esac
echo "Running, please wait..."
aws ecs wait tasks-stopped --region "$REGION" --cluster "$NAME" --tasks "$ARN"
aws logs get-log-events --region "$REGION" --log-group-name "/$NAME/$APP" --start-from-head \
  --log-stream-name "app/app/${ARN##*/}" --query 'events[].[message]' --output text
CODE="$(aws ecs describe-tasks --region "$REGION" --cluster "$NAME" --tasks "$ARN" \
  --query 'tasks[0].containers[0].exitCode' --output text)"
[ "$CODE" = 0 ] || { echo "Failed with exit code $CODE"; exit 1; }
