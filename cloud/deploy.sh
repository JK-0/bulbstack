#!/bin/sh
# Builds the API image and deploys everything to AWS.
# Usage: ./deploy.sh india [terraform apply options]
set -eu
cd "$(dirname "$0")"
[ $# -ge 1 ] || { echo "Usage: ./deploy.sh ENVIRONMENT"; exit 1; }
ENV="$1"; shift
VARS="envs/$ENV.tfvars"
CERTS=../api/certs/api
for f in "$VARS" "envs/$ENV.backend.hcl" ../factory/out/ca.pem "$CERTS/api.pem" "$CERTS/api.key"; do
  [ -f "$f" ] || { echo "Missing $f. See README.md"; exit 1; }
done
if [ -n "$(git status --porcelain -- ../api)" ]; then
  echo "Commit your changes in api/ first, so that the image matches a commit."; exit 1
fi

TF_VAR_image_tag="$(git rev-parse --short=12 HEAD)"
TF_VAR_bulb_ca_pem="$(cat ../factory/out/ca.pem)"
TF_VAR_api_cert_pem="$(cat "$CERTS/api.pem")"
export TF_VAR_image_tag TF_VAR_bulb_ca_pem TF_VAR_api_cert_pem

terraform init -reconfigure -input=false -backend-config="envs/$ENV.backend.hcl"

echo "== 1/3 Image registry and secret"
terraform apply -var-file="$VARS" "$@" \
  -target=aws_ecr_repository.api -target=aws_secretsmanager_secret.api_key

echo "== 2/3 API image $TF_VAR_image_tag and key"
REGION="$(terraform output -raw region)"
REPO="$(terraform output -raw repository)"
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO%%/*}"
if aws ecr describe-images --region "$REGION" --repository-name "${REPO#*/}" \
    --image-ids "imageTag=$TF_VAR_image_tag" >/dev/null 2>&1; then
  echo "Already uploaded"
else
  docker buildx build --platform linux/arm64 --provenance=false -t "$REPO:$TF_VAR_image_tag" --push ../api
fi
aws secretsmanager put-secret-value --region "$REGION" \
  --secret-id "$(terraform output -raw api_key_secret)" \
  --secret-string "file://$CERTS/api.key" --query VersionId --output text

echo "== 3/3 Everything else"
terraform apply -var-file="$VARS" "$@"
echo "Deployed: $(terraform output -raw app_url)"
