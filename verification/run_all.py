"""Full offline verification for the dispatch evolution package.

Order matters and mirrors the acceptance criteria: the empty
submission must fail, both implementations must pass, cheating
controls must be rejected, mutants must die, milestones and
checkpoints must replay, the SPDX scan must be clean, the isolated replay
must show the same contrast, and the checksum manifest must verify.
With --write-logs the real logs and reports are written into
verification/ and the manifest is regenerated; without it nothing in
the tree changes, so the manifest check stays meaningful.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def write_log(name, title, run, write_logs):
    print("%s exit=%d tests=%d failed=%d duration=%.3fs" % (
        name, run["exit_code"], run["tests_run"],
        len(run["failed_tests"]), run["duration_seconds"]))
    if write_logs:
        path = os.path.join(ROOT, "verification", name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(title + "\n")
            handle.write("command: python3 -m unittest discover "
                         "-s tests -v\n")
            handle.write("exit_code: %d\n" % run["exit_code"])
            handle.write("tests_run: %d\n" % run["tests_run"])
            handle.write("duration_seconds: %.3f\n"
                         % run["duration_seconds"])
            handle.write("\n" + run["output"])


def run_script(script, extra_args):
    command = [sys.executable,
               os.path.join(ROOT, "verification", script)] + extra_args
    result = subprocess.run(command, cwd=ROOT, capture_output=True,
                            text=True)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    return result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-logs", action="store_true")
    args = parser.parse_args()
    write_logs = args.write_logs
    failures = []

    with tempfile.TemporaryDirectory() as tmp:
        baseline = harness.copy_tree(ROOT, os.path.join(tmp, "baseline"))
        run = harness.run_tests(baseline)
        write_log("baseline_fail.log",
                  "Empty submission: untouched schema v1 starter",
                  run, write_logs)
        if run["exit_code"] == 0:
            failures.append("baseline unexpectedly passed")

        reference = harness.copy_tree(ROOT, os.path.join(tmp, "reference"))
        harness.apply_patch(reference, "solution/reference.patch")
        run = harness.run_tests(reference)
        write_log("reference_pass.log",
                  "Reference evolution applied from solution/reference.patch",
                  run, write_logs)
        if run["exit_code"] != 0:
            failures.append("reference failed")

        alternative = harness.copy_tree(
            ROOT, os.path.join(tmp, "alternative"))
        harness.apply_patch(alternative, "solution/alt_impl.patch")
        run = harness.run_tests(alternative)
        write_log("alternative_pass.log",
                  "Alternative evolution applied from solution/alt_impl.patch",
                  run, write_logs)
        if run["exit_code"] != 0:
            failures.append("alternative failed")

        neg_args = ["--root", ROOT]
        if write_logs:
            neg_args += ["--out", os.path.join(
                ROOT, "verification", "neg_controls.json"),
                "--log", os.path.join(
                    ROOT, "verification", "neg_controls.log")]
        if run_script("run_neg_controls.py", neg_args) != 0:
            failures.append("negative controls not all rejected")

        mutation_args = ["--root", ROOT]
        if write_logs:
            mutation_args += ["--out", os.path.join(
                ROOT, "verification", "mutation_report.json")]
        if run_script("run_mutations.py", mutation_args) != 0:
            failures.append("mutation kill rate below threshold")

        milestone_args = ["--root", reference, "--evidence-root", ROOT]
        if write_logs:
            milestone_args += ["--out", os.path.join(
                ROOT, "verification", "milestones_report.json")]
        if run_script("check_milestones.py", milestone_args) != 0:
            failures.append("milestone check failed")

    spdx_args = ["--root", ROOT]
    if write_logs:
        spdx_args += ["--out-json", os.path.join(
            ROOT, "verification", "spdx_inventory.json"),
            "--out-md", os.path.join(
                ROOT, "verification", "spdx_inventory.md")]
    if run_script("scan_spdx.py", spdx_args) != 0:
        failures.append("SPDX scan failed")

    trial_args = ["--root", ROOT]
    if write_logs:
        trial_args += ["--out-log", os.path.join(
            ROOT, "verification", "model_trial_log.jsonl"),
            "--out-report", os.path.join(
                ROOT, "verification", "model_trial_report.md")]
    if run_script("model_trial.py", trial_args) != 0:
        failures.append("isolated replay failed")

    container_args = ["--root", ROOT]
    if write_logs:
        container_args += ["--out", os.path.join(
            ROOT, "verification", "container_check.json"),
            "--log", os.path.join(
                ROOT, "verification", "container_check.log")]
    if run_script("check_container.py", container_args) != 0:
        failures.append("container contract check failed")

    if shutil.which("docker"):
        result = subprocess.run(
            ["docker", "compose", "build", "--no-cache", "solve"],
            cwd=ROOT, capture_output=True, text=True)
        print("docker compose build solve exit=%d" % result.returncode)
        if result.returncode != 0:
            sys.stdout.write(result.stdout[-2000:])
            sys.stderr.write(result.stderr[-2000:])
            failures.append("docker compose build solve failed")
    else:
        print("docker not available in this sandbox; container build "
              "not run here")

    if write_logs:
        run_script("make_manifest.py", [ROOT])
    manifest = os.path.join(ROOT, "verification", "SHA256SUMS")
    if os.path.exists(manifest):
        result = subprocess.run(
            ["sha256sum", "-c", "verification/SHA256SUMS"],
            cwd=ROOT, capture_output=True, text=True)
        ok_lines = [line for line in result.stdout.splitlines()
                    if line.endswith(": OK")]
        print("sha256sum verified %d files exit=%d"
              % (len(ok_lines), result.returncode))
        if result.returncode != 0:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            failures.append("sha256sum check failed")
    else:
        failures.append("verification/SHA256SUMS missing")

    if failures:
        print("run_all FAILED: %s" % "; ".join(failures))
        return 1
    print("run_all PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
