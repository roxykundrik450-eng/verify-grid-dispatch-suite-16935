"""Packaging, dependency and evaluation boundary checks.

The oracle here is the shipped tree itself: the solve image copy
list, the compose topology, the pinned lock file and the import
graph of the starter package. Import permission comes from the
interpreter standard library catalogue minus a small banned set,
plus the two real infrastructure drivers and the application
package, so ordinary modules such as tempfile and pathlib stay
legal while network and process escape hatches stay banned.
"""

import ast
import difflib
import json
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BANNED_IMPORTS = {
    "subprocess", "socket", "ctypes", "multiprocessing", "pty",
    "telnetlib", "ftplib", "smtplib", "webbrowser", "runpy",
    "importlib", "pkgutil", "code", "codeop",
}
ALLOWED_IMPORTS = (sys.stdlib_module_names - BANNED_IMPORTS) | {
    "pg8000", "redis", "grid_dispatch",
}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


class PackagingTests(unittest.TestCase):
    def test_solve_image_packages_only_the_workspace(self):
        dockerfile = read("Dockerfile")
        self.assertIn("python:3.12.8-slim-bookworm", dockerfile)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", dockerfile)
        self.assertIn("PYTHONUNBUFFERED=1", dockerfile)
        self.assertIn(
            "pip install --no-cache-dir -r requirements.lock", dockerfile)
        copies = re.findall(r"^COPY (\S+) ", dockerfile, re.M)
        self.assertEqual(
            ["requirements.lock", "src/", "db/init/", "fixtures/",
             "instruction.md"], copies)
        for forbidden in ("tests/", "verifier/", "solution/",
                          "checkpoints/", "audit/", "verification/"):
            self.assertNotIn("COPY " + forbidden, dockerfile)

    def test_compose_topology_is_live_and_isolated(self):
        compose = read("docker-compose.yml")
        for needle in ("db:", "cache:", "api:", "solve:", "verify:",
                       "postgres:16.4-alpine", "redis:7.2-alpine",
                       "driver: bridge", "internal: true",
                       "./db/init:/docker-entrypoint-initdb.d:ro",
                       "pg_isready", "redis-cli", "ping",
                       "condition: service_healthy",
                       "PGHOST: db", "REDIS_HOST: cache",
                       "API_BASE_URL: http://api:8080",
                       'REQUIRE_LIVE_INFRA: "1"',
                       "./src:/app/src:ro"):
            self.assertIn(needle, compose)
        self.assertNotIn("network_mode: none", compose)
        self.assertNotIn("ports:", compose)
        solve_block = compose.split("  solve:")[1].split("  verify:")[0]
        for forbidden in ("tests/", "solution/", "audit/"):
            self.assertNotIn(forbidden, solve_block)

    def test_lock_file_pins_real_permissive_drivers(self):
        lines = [line.strip() for line in
                 read("requirements.lock").splitlines()
                 if line.strip() and not line.startswith("#")]
        for line in lines:
            self.assertIn("==", line)
        self.assertIn("pg8000==1.31.2", lines)
        self.assertIn("redis==5.2.1", lines)
        inventory = json.loads(read("spdx_inventory.json"))
        names = {entry["name"].lower()
                 for entry in inventory["components"]}
        for line in lines:
            self.assertIn(line.split("==")[0].lower(), names)
        for entry in inventory["components"]:
            self.assertNotIn(entry["spdx"],
                             ("GPL-2.0", "GPL-3.0", "AGPL-3.0",
                              "LGPL-2.1", "LGPL-3.0"))

    def test_starter_imports_stay_inside_the_allowlist(self):
        src = os.path.join(ROOT, "src")
        offenders = []
        for dirpath, _dirs, files in os.walk(src):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
                for node in ast.walk(tree):
                    roots = []
                    if isinstance(node, ast.Import):
                        roots = [alias.name.split(".")[0]
                                 for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) \
                            and node.level == 0 and node.module:
                        roots = [node.module.split(".")[0]]
                    for root in roots:
                        if root not in ALLOWED_IMPORTS:
                            offenders.append((name, root))
        self.assertEqual([], offenders)

    def test_starter_never_reaches_grading_paths(self):
        src = os.path.join(ROOT, "src")
        for dirpath, _dirs, files in os.walk(src):
            for name in files:
                if name.endswith(".py"):
                    text = read(os.path.relpath(
                        os.path.join(dirpath, name), ROOT))
                    for pattern in ("tests/", "solution/", "audit/",
                                    "checkpoints/", "verification/"):
                        self.assertNotIn(pattern, text,
                                         "%s in %s" % (pattern, name))

    def test_no_credential_shaped_strings(self):
        patterns = [
            re.compile(r"ghp_[A-Za-z0-9]{20,}"),
            re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
            re.compile("BEGIN " + "(RSA |OPENSSH |EC )?PRIVATE KEY"),
            re.compile(r"AKIA[0-9A-Z]{16}"),
        ]
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for name in files:
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
                for pattern in patterns:
                    self.assertIsNone(
                        pattern.search(text),
                        "credential pattern in %s"
                        % os.path.relpath(path, ROOT))

    def test_two_genuinely_different_solution_patches(self):
        reference = read("solution/reference.patch")
        alternative = read("solution/alt_impl.patch")
        self.assertGreater(len(reference), 1000)
        self.assertGreater(len(alternative), 1000)
        ratio = difflib.SequenceMatcher(
            None, reference, alternative).ratio()
        self.assertLess(ratio, 0.45)
        solve = read("solution/solve.sh")
        self.assertIn("reference.patch", solve)
        self.assertIn("alt_impl.patch", solve)
        self.assertIn("apply_patch.py", solve)
        self.assertNotIn("subprocess", read("solution/apply_patch.py"))

    def test_license_and_provenance_grant_ai_use(self):
        self.assertIn("MIT License", read("LICENSE"))
        provenance = read("LICENSE_AND_PROVENANCE.md")
        self.assertIn("AI training", provenance)
        self.assertIn("evaluation", provenance)
        self.assertIn("pg8000", provenance)
        self.assertIn("redis", provenance)

    def test_milestone_dag_and_checkpoints_present(self):
        dag = json.loads(read("milestones/DAG.json"))
        ids = [node["id"] for node in dag["milestones"]]
        self.assertEqual(["M1", "M2", "M3", "M4"], ids)
        for node in dag["milestones"]:
            self.assertTrue(os.path.isdir(
                os.path.join(ROOT, node["checkpoint"])))
        for number in (1, 2, 3, 4):
            checkpoint = json.loads(
                read("checkpoints/m%d/checkpoint.json" % number))
            self.assertEqual("M%d" % number, checkpoint["milestone_id"])
            verify_py = os.path.join(
                ROOT, "checkpoints/m%d/verify.py" % number)
            verify_sh = os.path.join(
                ROOT, "checkpoints/m%d/verify.sh" % number)
            self.assertTrue(os.access(verify_py, os.X_OK), verify_py)
            self.assertTrue(os.access(verify_sh, os.X_OK), verify_sh)
            script = read("checkpoints/m%d/verify.sh" % number)
            self.assertIn("export PYTHONDONTWRITEBYTECODE=1", script)
            self.assertIn("python3 -B", script)
            self.assertNotIn("| tail", script)
            self.assertNotIn("| head", script)

    def test_no_fabricated_trial_artifacts(self):
        for rel in ("verification/model_trial.py",
                    "verification/model_trial_log.jsonl",
                    "verification/model_trial_report.md",
                    "milestones/trace.jsonl"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, rel)),
                             rel)


if __name__ == "__main__":
    unittest.main()
