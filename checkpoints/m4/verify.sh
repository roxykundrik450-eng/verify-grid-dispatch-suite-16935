#!/bin/sh
# Checkpoint M4 replay: packaging and compose topology. Exit status is preserved.
set -u
export PYTHONDONTWRITEBYTECODE=1
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp)
python3 -B "$here/verify.py" > "$tmp" 2>&1
status=$?
cat "$tmp"
rm -f "$tmp"
if [ "$status" -ne 0 ]; then
    exit 1
fi
exit 0
