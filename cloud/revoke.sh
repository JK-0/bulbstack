#!/bin/sh
# Blocks a stolen or hacked bulb. Usage: ./revoke.sh b-0123456789ab
set -eu
cd "$(dirname "$0")"
CERT="../factory/out/${1:?Give the bulb ID}/device.pem"
REGION="$(terraform output -raw region)"
# AWS IoT uses the SHA-256 of the certificate as its ID.
ID="$(openssl x509 -in "$CERT" -outform der | openssl dgst -sha256 -r | cut -d' ' -f1)"
# Register it first if the bulb never connected, or it could still join later.
aws iot describe-certificate --region "$REGION" --certificate-id "$ID" >/dev/null 2>&1 ||
  aws iot register-certificate-without-ca --region "$REGION" --certificate-pem "file://$CERT" --status INACTIVE >/dev/null
aws iot update-certificate --region "$REGION" --certificate-id "$ID" --new-status REVOKED
echo "Blocked $1"
