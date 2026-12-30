"""Pure standard library unified diff applier.

The grading image is a slim Python container with no version control
or patch binaries guaranteed, so solution patches are applied by this
script instead. It parses unified diffs with a/ and b/ prefixes,
verifies every context and removed line against the target tree
before writing anything, and refuses a patch that does not match.
"""

import os
import re
import sys

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _strip_prefix(path):
    path = path.strip().split("\t")[0]
    if path == "/dev/null":
        return None
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def parse_patch(text):
    """Parse unified diff text into per-file hunk lists."""
    files = []
    current = None
    hunk = None
    for line in text.splitlines():
        if line.startswith("--- "):
            current = {"old": _strip_prefix(line[4:]), "new": None,
                       "hunks": []}
            files.append(current)
            hunk = None
        elif line.startswith("+++ ") and current is not None:
            current["new"] = _strip_prefix(line[4:])
        elif line.startswith("@@ ") and current is not None:
            match = HUNK_HEADER.match(line)
            if not match:
                raise ValueError("malformed hunk header %r" % line)
            hunk = {
                "old_start": int(match.group(1)),
                "old_count": int(match.group(2) or 1),
                "new_start": int(match.group(3)),
                "new_count": int(match.group(4) or 1),
                "lines": [],
            }
            current["hunks"].append(hunk)
        elif hunk is not None and line[:1] in (" ", "-", "+", "\\"):
            hunk["lines"].append(line)
        elif line.startswith("diff "):
            hunk = None
    if not files:
        raise ValueError("patch contains no file diffs")
    return files


def _apply_hunks(original_lines, hunks, rel_path):
    result = list(original_lines)
    offset = 0
    for hunk in hunks:
        old_block = [line[1:] for line in hunk["lines"]
                     if line[:1] in (" ", "-")]
        new_block = [line[1:] for line in hunk["lines"]
                     if line[:1] in (" ", "+")]
        if len(old_block) != hunk["old_count"]:
            raise ValueError("%s: hunk old count mismatch" % rel_path)
        if len(new_block) != hunk["new_count"]:
            raise ValueError("%s: hunk new count mismatch" % rel_path)
        start = hunk["old_start"] - 1 + offset
        if hunk["old_count"] == 0:
            start = hunk["old_start"] + offset
        found = None
        for candidate in (start, start - 1, start + 1, start - 2,
                          start + 2):
            if candidate < 0:
                continue
            if result[candidate:candidate + len(old_block)] == old_block:
                found = candidate
                break
        if found is None:
            # Wider search for a unique exact match of the old block.
            matches = [index for index in range(
                0, len(result) - len(old_block) + 1)
                if result[index:index + len(old_block)] == old_block]
            if len(matches) != 1:
                raise ValueError(
                    "%s: hunk at line %d does not match the target tree"
                    % (rel_path, hunk["old_start"]))
            found = matches[0]
        result[found:found + len(old_block)] = new_block
        offset += len(new_block) - len(old_block) + (found - start)
    return result


def apply_patch(patch_path, target_root):
    """Apply one patch file to a target tree, verifying before writing."""
    with open(patch_path, encoding="utf-8") as handle:
        files = parse_patch(handle.read())
    pending = []
    for entry in files:
        rel_path = entry["new"] or entry["old"]
        if rel_path is None or rel_path.startswith(".."):
            raise ValueError("unsafe patch path %r" % (rel_path,))
        target_path = os.path.join(target_root, rel_path)
        if entry["old"] is None:
            original_lines = []
        else:
            with open(os.path.join(target_root, entry["old"]),
                      encoding="utf-8") as handle:
                original_lines = handle.read().splitlines()
        updated_lines = _apply_hunks(original_lines, entry["hunks"],
                                     rel_path)
        pending.append((target_path, "\n".join(updated_lines) + "\n"))
    for target_path, content in pending:
        directory = os.path.dirname(target_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as handle:
            handle.write(content)
    return [os.path.relpath(path, target_root) for path, _ in pending]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        sys.stderr.write("usage: apply_patch.py PATCH TARGET_ROOT\n")
        return 2
    changed = apply_patch(argv[0], argv[1])
    for rel_path in changed:
        print("patched %s" % rel_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
