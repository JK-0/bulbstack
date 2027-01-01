#!/bin/sh
# Prepares a cloud server. Usage: ./setup.sh [public hostname of the broker]
set -eu
cd "$(dirname "$0")"
umask 077
HOST="${1:-localhost}"
mkdir -p data/mosquitto
[ -f .env ] || {
  echo "DB_PASSWORD=$(openssl rand -hex 24)"
  echo "HOST_UID=$(id -u)"
  echo "HOST_GID=$(id -g)"
} > .env
docker compose build -q api
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD/..:/work" -w /work/factory \
  "$(docker compose config --images | grep -- -api)" python factory.py init --host "$HOST"
echo "Ready. Start it with: docker compose up -d"
