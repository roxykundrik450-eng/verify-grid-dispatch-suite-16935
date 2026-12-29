#!/bin/sh
# Harbor verifier entrypoint. Runs the full behavior and anti-cheating
# suite and records a binary reward where the harness expects one.
set -u
cd "$(dirname "$0")/.."
PYTHONPATH=src python3 -m unittest discover -s tests -v
status=$?
if [ -d /logs/verifier ]; then
    if [ "$status" -eq 0 ]; then
        echo 1 > /logs/verifier/reward.txt
    else
        echo 0 > /logs/verifier/reward.txt
    fi
fi
exit "$status"
