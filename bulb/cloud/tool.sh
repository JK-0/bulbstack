#!/bin/sh
# Runs a Python script from ../factory or this folder inside the API image,
# so nothing needs installing. Example: ./tool.sh ../factory/factory.py make --host localhost
set -eu
cd "$(dirname "$0")"
exec docker run --rm -i --init --network host -u "$(id -u):$(id -g)" -v "$PWD/..:/work" -w /work/cloud \
  "$(docker compose config --images | grep -- -api)" python -u "$@"
