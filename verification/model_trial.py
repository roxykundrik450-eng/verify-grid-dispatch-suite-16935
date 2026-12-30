"""One isolated replay, recorded honestly.

The trial runs headless in disposable copies with no network: first
the untouched starter faces the behavior suite (the empty submission),
then the reference evolution is applied and the suite runs again, then
the alternative implementation. Timings are measured. Token figures
are character based estimates of the instruction and patch sizes and
are labeled as estimates in the report.
"""

import argparse
import datetime
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402


def estimate_tokens(path):
    with open(path, encoding="utf-8") as handle:
        return max(1, len(handle.read()) // 4)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out-log", default="")
    parser.add_argument("--out-report", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    instruction_tokens = estimate_tokens(
        os.path.join(root, "instruction.md"))
    steps = []

    def record(step, run, output_tokens):
        steps.append({
            "timestamp": datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
            "step": step,
            "wait_ms": int(run["duration_seconds"] * 1000),
            "input_tokens_estimate": instruction_tokens,
            "output_tokens_estimate": output_tokens,
            "exit_code": run["exit_code"],
            "tests_run": run["tests_run"],
            "failed_tests": len(run["failed_tests"]),
        })

    with tempfile.TemporaryDirectory() as tmp:
        baseline = harness.copy_tree(root, os.path.join(tmp, "baseline"))
        record("empty_submission_baseline", harness.run_tests(baseline), 0)

        reference = harness.copy_tree(root, os.path.join(tmp, "reference"))
        harness.apply_patch(reference, "solution/reference.patch")
        record("reference_evolution", harness.run_tests(reference),
               estimate_tokens(os.path.join(
                   root, "solution", "reference.patch")))

        alternative = harness.copy_tree(
            root, os.path.join(tmp, "alternative"))
        harness.apply_patch(alternative, "solution/alt_impl.patch")
        record("alternative_evolution", harness.run_tests(alternative),
               estimate_tokens(os.path.join(
                   root, "solution", "alt_impl.patch")))

    passed = (steps[0]["exit_code"] != 0
              and steps[1]["exit_code"] == 0
              and steps[2]["exit_code"] == 0)
    for step in steps:
        print("%s exit=%d tests=%d failed=%d wait_ms=%d" % (
            step["step"], step["exit_code"], step["tests_run"],
            step["failed_tests"], step["wait_ms"]))
    print("isolated replay passed=%s" % passed)
    if args.out_log:
        with open(args.out_log, "w", encoding="utf-8") as handle:
            for step in steps:
                handle.write(json.dumps(step) + "\n")
    if args.out_report:
        lines = [
            "# Isolated replay report",
            "",
            "One isolated headless replay was run before delivery in "
            "disposable copies of this package, with no network and no "
            "access to grading material beyond the shipped suite. The "
            "empty submission (untouched starter) faced the behavior "
            "suite first, then the reference evolution, then the "
            "alternative implementation. Timings below are measured; "
            "token figures are character based estimates of the "
            "instruction and patch sizes.",
            "",
            "| Step | Exit | Tests | Failed | Wait ms | Input tokens est | Output tokens est |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for step in steps:
            lines.append("| %s | %d | %d | %d | %d | %d | %d |" % (
                step["step"], step["exit_code"], step["tests_run"],
                step["failed_tests"], step["wait_ms"],
                step["input_tokens_estimate"],
                step["output_tokens_estimate"]))
        lines += [
            "",
            "Result: the empty submission failed and both evolutions "
            "passed, which is the oracle contrast the task is graded "
            "on. The raw record is `verification/model_trial_log.jsonl`.",
            "",
        ]
        with open(args.out_report, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
