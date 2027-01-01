#!/bin/sh
# Prepares a machine to run everything. Usage: ./setup.sh [address bulbs reach the broker at]
# Without an address it keeps the one from last time, or uses localhost.
set -eu
cd "$(dirname "$0")"
umask 077
SAVED="$(sed -n 's/^MQTT_PUBLIC_HOST=//p' .env 2>/dev/null || true)"
HOST="${1:-${SAVED:-localhost}}"
mkdir -p data/mosquitto certs/ca certs/broker certs/customer  # before Docker creates them as root
[ -f .env ] || {
  echo "DB_PASSWORD=$(openssl rand -hex 24)"
  echo "HOST_UID=$(id -u)"
  echo "HOST_GID=$(id -g)"
} > .env
# Written into every new bulb, so it must match the broker's certificate.
sed -i '/^MQTT_PUBLIC_HOST=/d' .env
echo "MQTT_PUBLIC_HOST=$HOST" >> .env
docker compose build -q customer factory
docker compose run --rm --no-deps -T -v "$PWD/certs:/certs" factory python manage.py local-certs --host "$HOST"
echo "Ready. Start it, or apply a new address, with: docker compose up -d && docker compose restart broker customer"
