#!/bin/sh
# Apply the reference evolution to the starter workspace.
# Run from the repository root (or /app inside a grading harness that
# mounts the full package). Uses git apply when available and falls
# back to patch, so no network or extra tooling is required.
set -eu
cd "$(dirname "$0")/.."
if command -v git >/dev/null 2>&1; then
    git apply solution/reference.patch
else
    patch -p1 < solution/reference.patch
fi
echo "reference dispatch evolution applied"
