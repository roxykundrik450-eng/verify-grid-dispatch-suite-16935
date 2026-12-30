#!/bin/sh
# Apply a schema v2 dispatch implementation to a workspace tree.
# Usage:
#   bash solution/solve.sh [target_root]
#   ALT=1 bash solution/solve.sh [target_root]
# Without a target argument the repository root is patched. The patch
# applier is pure Python standard library, so no version control or
# patch binaries are required in the grading image.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
target_root=${1:-$(dirname -- "$script_dir")}
if [ "${ALT:-0}" = "1" ]; then
    patch_file="$script_dir/alt_impl.patch"
    label="alternative"
else
    patch_file="$script_dir/reference.patch"
    label="reference"
fi
python3 "$script_dir/apply_patch.py" "$patch_file" "$target_root"
echo "$label dispatch evolution applied to $target_root"
