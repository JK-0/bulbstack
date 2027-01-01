#!/bin/sh
# Builds both apps and deploys everything to AWS.
# Usage: ./deploy.sh india [terraform apply options]
set -eu
cd "$(dirname "$0")"
[ $# -ge 1 ] || { echo "Usage: ./deploy.sh ENVIRONMENT"; exit 1; }
ENV="$1"; shift
VARS="envs/$ENV.tfvars"
for f in "$VARS" "envs/$ENV.backend.hcl"; do
  [ -f "$f" ] || { echo "Missing $f. See README.md"; exit 1; }
done
CODE="../Dockerfile ../.dockerignore ../requirements.txt ../common ../customer-app ../factory-app"
if [ -n "$(git status --porcelain -- $CODE)" ]; then
  echo "Commit your changes to the apps first, so that the images match a commit."; exit 1
fi
umask 077
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
trap 'exit 1' INT TERM
out() { terraform output -raw "$1"; }
saved() { aws ssm get-parameter --region "$REGION" --name "/$NAME/$1" --query Parameter.Value --output text; }
exists() { # asks AWS, and stops on any error other than "not found"
  if saved "$1" >/dev/null 2>"$TMP/error"; then return 0; fi
  grep -q ParameterNotFound "$TMP/error" && return 1
  cat "$TMP/error" >&2; exit 1
}
save() { aws ssm put-parameter --region "$REGION" --name "/$NAME/$1" --type String --value "file://$2" >/dev/null; }

TF_VAR_image_tag="$(git rev-parse --short=12 HEAD)"
TF_VAR_bulb_ca_pem=pending TF_VAR_api_csr_pem=pending
export TF_VAR_image_tag TF_VAR_bulb_ca_pem TF_VAR_api_csr_pem
terraform init -reconfigure -input=false -backend-config="envs/$ENV.backend.hcl"

echo "== 1/4 Image registries and keys"
terraform apply -var-file="$VARS" "$@" -target=aws_ecr_repository.app \
  -target=aws_secretsmanager_secret.api_key -target=aws_kms_key.ca
NAME="$(out name)" REGION="$(out region)"

echo "== 2/4 Images $TF_VAR_image_tag"
for APP in customer factory; do
  REPO="$(terraform output -json repositories | python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' $APP)"
  aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO%%/*}"
  if aws ecr describe-images --region "$REGION" --repository-name "${REPO#*/}" \
      --image-ids "imageTag=$TF_VAR_image_tag" >/dev/null 2>&1; then
    echo "$APP: already uploaded"
  else
    docker buildx build --platform linux/arm64 --provenance=false --build-arg APP=$APP-app \
      -t "$REPO:$TF_VAR_image_tag" --push ..
  fi
done

echo "== 3/4 Certificates (made once, then reused)"
if ! exists ca-certificate; then
  aws configure export-credentials --format env-no-export > "$TMP/env"
  docker run --rm --platform linux/arm64 --env-file "$TMP/env" "$REPO:$TF_VAR_image_tag" \
    python manage.py kms-authority "$(out ca_key)" "$REGION" > "$TMP/ca.pem"
  openssl x509 -in "$TMP/ca.pem" -noout
  save ca-certificate "$TMP/ca.pem"
fi
if ! exists iot-request; then
  openssl ecparam -name prime256v1 -genkey -noout -out "$TMP/iot.key"
  openssl req -new -key "$TMP/iot.key" -subj /CN=api -out "$TMP/iot.csr"
  aws secretsmanager put-secret-value --region "$REGION" --secret-id "$(out api_key_secret)" \
    --secret-string "file://$TMP/iot.key" >/dev/null
  save iot-request "$TMP/iot.csr"
fi
TF_VAR_bulb_ca_pem="$(saved ca-certificate)"
TF_VAR_api_csr_pem="$(saved iot-request)"

echo "== 4/4 Everything else"
terraform apply -var-file="$VARS" "$@"
echo "Customer app: $(out customer_url)"
echo "Factory app:  $(out factory_url)"
