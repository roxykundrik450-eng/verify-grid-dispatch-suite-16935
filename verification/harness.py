"""Shared helpers for the verification runners.

Every check runs in a disposable copy of the package so the delivered
tree stays in its starter state: baseline first, then the reference
patch, then the alternative patch, then mutated or cheating variants.
"""

import os
import re
import shutil
import subprocess
import sys
import time

IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc",
                                ".pytest_cache", ".ruff_cache")


def copy_tree(source, destination):
    shutil.copytree(source, destination, ignore=IGNORE)
    return destination


def apply_patch(root, patch_rel):
    patch_path = os.path.join(root, patch_rel)
    applier = os.path.join(root, "solution", "apply_patch.py")
    result = subprocess.run(
        [sys.executable, applier, patch_path, root], cwd=root,
        capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("patch %s failed: %s%s" % (
            patch_rel, result.stdout, result.stderr))
    return result


def run_tests(root):
    env = dict(os.environ)
    for name in ("REQUIRE_LIVE_INFRA", "PGHOST", "REDIS_HOST",
                 "API_BASE_URL"):
        env.pop(name, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.path.join(root, "src")
    started = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=root, env=env, capture_output=True, text=True, timeout=600)
    duration = time.monotonic() - started
    output = result.stdout + result.stderr
    return {
        "exit_code": result.returncode,
        "duration_seconds": round(duration, 3),
        "output": output,
        "tests_run": _tests_run(output),
        "failed_tests": _failed_tests(output),
    }


def _tests_run(output):
    match = re.search(r"Ran (\d+) tests", output)
    return int(match.group(1)) if match else 0


def _failed_tests(output):
    names = re.findall(r"^(?:FAIL|ERROR): (\S+)", output, re.M)
    return sorted(set(names))


def replace_once(root, rel_path, old, new):
    path = os.path.join(root, rel_path)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    count = text.count(old)
    if count != 1:
        raise RuntimeError("%s: pattern occurs %d times: %r"
                           % (rel_path, count, old[:60]))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace(old, new))
