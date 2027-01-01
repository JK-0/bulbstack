#!/bin/sh
# Tests both apps in a throwaway copy, on its own ports and database.
# Your running stack, accounts and bulbs are not touched.
set -eu
cd "$(dirname "$0")"
DIR="$(mktemp -d)"
export COMPOSE_PROJECT_NAME=bulb-test COMPOSE_PROFILES=https SUBNET=172.30.58.0/24
export CUSTOMER_PORT=18081 FACTORY_PORT=18082 MQTT_PORT=18883 HTTP_PORT=18080 HTTPS_PORT=18443 MQTT_BIND=127.0.0.1
export CUSTOMER_URL=http://test.invalid FACTORY_URL=http://factory.invalid SMTP_HOST=
finish() {
  code=$?
  cd "$DIR/local"
  [ $code = 0 ] || docker compose logs --tail 30 customer factory broker proxy || true
  docker compose down -v --rmi local >/dev/null 2>&1 || true
  cd / && rm -rf "$DIR"
}
trap finish EXIT
trap 'exit 1' INT TERM

mkdir "$DIR/local"
cp -r ../common ../customer-app ../factory-app ../Dockerfile ../.dockerignore ../requirements.txt "$DIR/"
cp -r broker Caddyfile compose.yaml setup.sh tool.sh ./*.py "$DIR/local/"
cd "$DIR/local"
./setup.sh localhost >/dev/null
docker compose up -d --wait 2>/dev/null
docker compose exec -T factory python manage.py invite Boss@Example.com > invite.txt
# Without an SMTP server the apps log their emails; the test reads them from here.
docker compose logs -f --no-log-prefix customer factory > apps.log 2>&1 &
./tool.sh test_local.py
