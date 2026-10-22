#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
export PYTHONPATH="$PWD/boolnet_random_walk${PYTHONPATH:+:$PYTHONPATH}"
exec boolnet_random_walk/.venv/bin/python -m boolnet_random_walk.wall_timing "$@"
