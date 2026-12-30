"""Negative controls: partial or cheating implementations must fail.

Each control starts from the reference implementation and removes one
protection a lazy solver might skip. The behavior suite has to reject
every control for a named reason.
"""

import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

CONTROLS = [
    {
        "id": "ignore_demand_response_cap",
        "file": "src/grid_dispatch/feeder.py",
        "old": "        cap = min(cap, dr_cap_wh)",
        "new": "        cap = cap",
        "cheat": "planner serves load through the demand-response window",
    },
    {
        "id": "drop_spinning_reserve",
        "file": "src/grid_dispatch/units.py",
        "old": 'return config["min_soc_wh"] + config["reserve_wh"]',
        "new": 'return config["min_soc_wh"]',
        "cheat": "reserve energy is spent as ordinary battery capacity",
    },
    {
        "id": "ignore_carbon_cap",
        "file": "src/grid_dispatch/planner.py",
        "old": "        ceiling = min(ceiling, max(0, carbon_ceiling))",
        "new": "        ceiling = ceiling",
        "cheat": "planner never clamps grid import to the carbon budget",
    },
    {
        "id": "truncate_settlement_units",
        "file": "src/grid_dispatch/units.py",
        "old": "return grid_wh * price_milli_per_kwh // 1000",
        "new": "return grid_wh * price_milli_per_kwh // 10000",
        "cheat": "settlement under-reports cost by a factor of ten",
    },
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="")
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    results = []
    log_lines = []
    with tempfile.TemporaryDirectory() as tmp:
        reference = harness.copy_tree(root, os.path.join(tmp, "reference"))
        harness.apply_patch(reference, "solution/reference.patch")
        for control in CONTROLS:
            work = harness.copy_tree(
                reference, os.path.join(tmp, control["id"]))
            harness.replace_once(work, control["file"],
                                 control["old"], control["new"])
            run = harness.run_tests(work)
            rejected = run["exit_code"] != 0
            results.append({
                "id": control["id"],
                "cheat": control["cheat"],
                "rejected": rejected,
                "exit_code": run["exit_code"],
                "tests_run": run["tests_run"],
                "duration_seconds": run["duration_seconds"],
                "failed_tests": run["failed_tests"],
            })
            log_lines.append(
                "%s rejected=%s exit=%d tests=%d failed=%d" % (
                    control["id"], rejected, run["exit_code"],
                    run["tests_run"], len(run["failed_tests"])))
            for name in run["failed_tests"]:
                log_lines.append("  failing: %s" % name)
    report = {
        "controls": results,
        "total": len(results),
        "rejected": sum(1 for r in results if r["rejected"]),
    }
    print("\n".join(log_lines))
    print("negative controls rejected %d/%d"
          % (report["rejected"], report["total"]))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    if args.log:
        with open(args.log, "w", encoding="utf-8") as handle:
            handle.write("\n".join(log_lines) + "\n")
            handle.write("negative controls rejected %d/%d\n"
                         % (report["rejected"], report["total"]))
    return 0 if report["rejected"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
