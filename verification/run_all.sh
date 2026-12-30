#!/bin/sh
# Offline verification entrypoint. Live Postgres, Redis and HTTP
# checks run through the compose verify service instead. Pass
# --write-logs to refresh the recorded logs, reports and manifest.
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
exec python3 -B verification/run_all.py "$@"
