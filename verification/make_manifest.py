"""Regenerate verification/SHA256SUMS over the delivered tree."""

import hashlib
import os
import sys

MANIFEST = os.path.join("verification", "SHA256SUMS")
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv"}


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    entries = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if rel == MANIFEST or name.endswith(".pyc"):
                continue
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            entries.append("%s  %s" % (digest, rel))
    entries.sort(key=lambda line: line.split("  ", 1)[1])
    with open(os.path.join(root, MANIFEST), "w", encoding="utf-8") as handle:
        handle.write("\n".join(entries) + "\n")
    print("manifest entries %d" % len(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
