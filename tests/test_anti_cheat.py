"""Anti-cheating and packaging checks.

These tests guard the evaluation boundary: the solve image must not
contain tests, solutions, checkpoints or verification artifacts, the
starter must not import test code, dependencies stay pinned and
permissive, and no credential-shaped strings ship in the package.
"""

import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


class PackagingTests(unittest.TestCase):
    def test_solve_image_excludes_grading_artifacts(self):
        dockerfile = read("Dockerfile")
        for forbidden in ("tests", "solution", "checkpoints",
                          "verification", "milestones"):
            self.assertNotIn("COPY %s" % forbidden, dockerfile)
            self.assertNotIn("COPY ./%s" % forbidden, dockerfile)
        self.assertIn("python:3.12.8-slim-bookworm", dockerfile)

    def test_compose_topology_is_multi_service_and_isolated(self):
        compose = read("docker-compose.yml")
        self.assertIn("solve:", compose)
        self.assertIn("postgres:", compose)
        self.assertIn("redis:", compose)
        self.assertIn("postgres:16-alpine", compose)
        self.assertIn("redis:7.2-alpine", compose)
        self.assertIn("Dockerfile", compose)
        self.assertIn("./db/init:/docker-entrypoint-initdb.d:ro", compose)
        self.assertIn("pg_isready", compose)
        self.assertIn("redis-cli", compose)
        self.assertIn("condition: service_healthy", compose)
        self.assertIn("internal: true", compose)
        self.assertNotIn("/tests", compose)
        self.assertNotIn("/solution", compose)
        self.assertNotIn("ports:", compose)

    def test_requirements_pinned_and_permissive(self):
        lines = [line.strip() for line in read("requirements.txt").splitlines()
                 if line.strip() and not line.startswith("#")]
        for line in lines:
            self.assertIn("==", line)
        joined = " ".join(lines).lower()
        for banned in ("psycopg2", "mysqlclient", "certifi"):
            self.assertNotIn(banned, joined)

    def test_starter_does_not_import_tests_or_solution(self):
        src = os.path.join(ROOT, "src")
        for dirpath, _dirs, files in os.walk(src):
            for name in files:
                if name.endswith(".py"):
                    text = read(os.path.relpath(
                        os.path.join(dirpath, name), ROOT))
                    self.assertNotIn("import tests", text)
                    self.assertNotIn("from tests", text)
                    self.assertNotIn("solution/", text)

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
                        "credential pattern in %s" % os.path.relpath(path, ROOT))

    def test_two_distinct_solution_patches_exist(self):
        reference = read("solution/reference.patch")
        alternative = read("solution/alt_impl.patch")
        self.assertGreater(len(reference), 1000)
        self.assertGreater(len(alternative), 1000)
        self.assertNotEqual(reference, alternative)
        self.assertIn("planner.py", reference)
        self.assertIn("planner.py", alternative)
        solve = read("solution/solve.sh")
        self.assertIn("reference.patch", solve)
        self.assertIn("alt_impl.patch", solve)
        self.assertIn("apply_patch.py", solve)
        applier = read("solution/apply_patch.py")
        self.assertNotIn("subprocess", applier)

    def test_license_and_provenance_grant_ai_use(self):
        self.assertIn("MIT License", read("LICENSE"))
        provenance = read("PROVENANCE.md")
        self.assertIn("AI training", provenance)
        self.assertIn("evaluation", provenance)
        self.assertIn("SPDX", provenance)

    def test_milestone_dag_and_checkpoints_present(self):
        dag = json.loads(read("milestones/DAG.json"))
        ids = [node["id"] for node in dag["milestones"]]
        self.assertEqual(["M1", "M2", "M3", "M4"], ids)
        for number in (1, 2, 3, 4):
            checkpoint = json.loads(
                read("checkpoints/m%d/checkpoint.json" % number))
            self.assertEqual("M%d" % number, checkpoint["milestone_id"])
        for node in dag["milestones"]:
            checkpoint_dir = node["checkpoint"]
            self.assertTrue(os.path.isdir(os.path.join(ROOT, checkpoint_dir)))
            verify = os.path.join(ROOT, checkpoint_dir, "verify.py")
            self.assertTrue(os.access(verify, os.X_OK), verify)
        trace = [json.loads(line) for line in
                 read("milestones/trace.jsonl").splitlines() if line.strip()]
        self.assertGreaterEqual(len(trace), 4)
        self.assertEqual({"M1", "M2", "M3", "M4"},
                         {entry["milestone_id"] for entry in trace})
        for entry in trace:
            for field in ("timestamp", "wait_ms", "input_tokens",
                          "output_tokens", "milestone_id"):
                self.assertIn(field, entry)
            self.assertTrue(entry["timestamp"].endswith("Z"))
            self.assertIsInstance(entry["wait_ms"], (int, float))
            self.assertGreaterEqual(entry["input_tokens"], 0)
            self.assertGreaterEqual(entry["output_tokens"], 0)


if __name__ == "__main__":
    unittest.main()
