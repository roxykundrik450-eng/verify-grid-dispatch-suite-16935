#!/bin/sh
# Reproducible verification entrypoint. Works in a plain sandbox with
# Python 3.12 and inside a container; no network is used. Pass
# --write-logs to refresh the recorded logs, reports and manifest.
set -eu
cd "$(dirname "$0")/.."
exec python3 verification/run_all.py "$@"
