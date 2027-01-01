#!/bin/sh
# Prepares a machine to run everything. Usage: ./setup.sh [public hostname of the broker]
set -eu
cd "$(dirname "$0")"
umask 077
HOST="${1:-localhost}"
mkdir -p data/mosquitto certs/ca certs/broker certs/customer  # before Docker creates them as root
[ -f .env ] || {
  echo "DB_PASSWORD=$(openssl rand -hex 24)"
  echo "HOST_UID=$(id -u)"
  echo "HOST_GID=$(id -g)"
  echo "MQTT_PUBLIC_HOST=$HOST"
} > .env
docker compose build -q customer factory
docker compose run --rm --no-deps -T -v "$PWD/certs:/certs" factory python manage.py local-certs --host "$HOST"
echo "Ready. Start it with: docker compose up -d"
