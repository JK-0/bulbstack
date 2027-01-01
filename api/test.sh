#!/bin/sh
# Tests the API in a throwaway copy, on its own ports and database.
# Your running stack, accounts and bulb identities are not touched.
set -eu
cd "$(dirname "$0")"
DIR="$(mktemp -d)"
export COMPOSE_PROJECT_NAME=bulb-test COMPOSE_PROFILES=https SUBNET=172.30.58.0/24
export API_PORT=18081 MQTT_PORT=18883 HTTP_PORT=18080 HTTPS_PORT=18443 MQTT_BIND=127.0.0.1
export PUBLIC_URL=http://test.invalid SMTP_HOST= DOMAIN=localhost
finish() {
  code=$?
  cd "$DIR/api"
  [ $code = 0 ] || docker compose logs --tail 30 api broker proxy || true
  docker compose down -v --rmi local >/dev/null 2>&1 || true
  cd / && rm -rf "$DIR"
}
trap finish EXIT
trap 'exit 1' INT TERM

mkdir "$DIR/api" "$DIR/factory"
cp ../factory/*.py "$DIR/factory/"
cp -r app manage.py requirements.txt Dockerfile .dockerignore broker Caddyfile compose.yaml setup.sh tool.sh test_api.py "$DIR/api/"
cd "$DIR/api"
./setup.sh localhost >/dev/null
docker compose up -d --wait 2>/dev/null
./tool.sh ../factory/factory.py make --count 2 --host localhost >/dev/null
docker compose exec -T api python manage.py import < ../factory/out/devices.csv
# Without an SMTP server the API logs its emails; the test reads them from here.
docker compose logs -f --no-log-prefix api > api.log 2>&1 &
./tool.sh test_api.py $(tail -2 ../factory/out/devices.csv | cut -d, -f1)
