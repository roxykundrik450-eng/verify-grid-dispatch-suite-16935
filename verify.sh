#!/bin/sh
# One offline verify command from the repository root.
set -eu
cd "$(dirname "$0")"
exec verification/run_all.sh "$@"
