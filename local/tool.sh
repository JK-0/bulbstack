#!/bin/sh
# Runs a Python script from this folder without installing anything.
# Example: ./tool.sh virtual_bulb.py batch-1/b-0123456789ab
set -eu
cd "$(dirname "$0")"
exec docker run --rm -i --init --network host -u "$(id -u):$(id -g)" -v "$PWD:/work" -w /work \
  "$(docker compose config --images | grep -- -customer)" python -u "$@"
