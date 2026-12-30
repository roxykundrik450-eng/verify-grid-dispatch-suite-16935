"""Milestone, DAG, checkpoint and trace verification.

Run against a tree where the reference patch is applied (run_all.sh
does this) so checkpoint replay uses the schema v2 implementation.
Proves the DAG is acyclic, M1 to M4 checkpoints exist with the required
fields, the trace carries timing and token records, and the schema v1
M1 snapshot replays under v2 with its values preserved.
"""

import argparse
import json
import os
import sys

PENDING_EVIDENCE = {"verification/SHA256SUMS"}


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="")
    parser.add_argument("--evidence-root", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    evidence_root = os.path.abspath(args.evidence_root) if args.evidence_root else root
    problems = []

    dag = load_json(os.path.join(root, "milestones", "DAG.json"))
    nodes = {node["id"]: node for node in dag["milestones"]}
    if sorted(nodes) != ["M1", "M2", "M3", "M4"]:
        problems.append("DAG must contain exactly M1..M4")
    # Kahn topological sort for acyclicity.
    indegree = {node_id: 0 for node_id in nodes}
    for node in dag["milestones"]:
        for dependency in node["depends_on"]:
            if dependency not in nodes:
                problems.append("unknown dependency %s" % dependency)
            else:
                indegree[node["id"]] += 1
    queue = [n for n, degree in indegree.items() if degree == 0]
    visited = []
    while queue:
        current = queue.pop()
        visited.append(current)
        for node in dag["milestones"]:
            if current in node["depends_on"]:
                indegree[node["id"]] -= 1
                if indegree[node["id"]] == 0:
                    queue.append(node["id"])
    acyclic = len(visited) == len(nodes)
    if not acyclic:
        problems.append("DAG has a cycle")

    checkpoints = {}
    for number in (1, 2, 3, 4):
        rel = "checkpoints/m%d/checkpoint.json" % number
        checkpoint = load_json(os.path.join(root, rel))
        checkpoints[number] = checkpoint
        if checkpoint.get("milestone_id") != "M%d" % number:
            problems.append("%s milestone_id mismatch" % rel)
        for field in ("schema_version", "soc_wh", "grid_wh",
                      "interval_index", "settled_milli", "summary"):
            if field not in checkpoint:
                problems.append("%s missing %s" % (rel, field))
        for evidence in checkpoint.get("evidence", []):
            if evidence in PENDING_EVIDENCE:
                continue
            if not os.path.exists(os.path.join(evidence_root, evidence)):
                problems.append("%s evidence missing: %s" % (rel, evidence))
        if not os.path.exists(os.path.join(
                root, "checkpoints/m%d/README.md" % number)):
            problems.append("checkpoints/m%d/README.md missing" % number)
        verify_script = os.path.join(
            root, "checkpoints/m%d/verify.py" % number)
        if not os.access(verify_script, os.X_OK):
            problems.append(
                "checkpoints/m%d/verify.py missing or not executable"
                % number)
    for node in dag["milestones"]:
        checkpoint_path = os.path.join(root, node.get("checkpoint", ""))
        if not os.path.isdir(checkpoint_path):
            problems.append(
                "%s checkpoint is not a directory path" % node["id"])

    trace_path = os.path.join(root, "milestones", "trace.jsonl")
    with open(trace_path, encoding="utf-8") as handle:
        trace = [json.loads(line) for line in handle if line.strip()]
    traced = {entry.get("milestone_id") for entry in trace}
    if traced != {"M1", "M2", "M3", "M4"}:
        problems.append("trace must cover M1..M4, got %s" % sorted(
            str(item) for item in traced))
    for entry in trace:
        for field in ("timestamp", "wait_ms", "input_tokens",
                      "output_tokens", "milestone_id"):
            if field not in entry:
                problems.append("trace entry missing %s" % field)
        timestamp = entry.get("timestamp", "")
        if not (isinstance(timestamp, str)
                and timestamp.endswith("Z") and "T" in timestamp):
            problems.append("trace timestamp is not ISO-8601 UTC")
        if not isinstance(entry.get("wait_ms"), (int, float)) \
                or isinstance(entry.get("wait_ms"), bool):
            problems.append("trace wait_ms is not a number")
        for field in ("input_tokens", "output_tokens"):
            value = entry.get(field)
            if not isinstance(value, int) or isinstance(value, bool) \
                    or value < 0:
                problems.append("trace %s is not a nonnegative int" % field)

    sys.path.insert(0, os.path.join(root, "src"))
    from grid_dispatch import generate_day, replay_checkpoint
    replayed = replay_checkpoint(checkpoints[1], generate_day())
    replay_ok = (
        replayed["schema_version"] == 2
        and replayed["replayed_from_schema_version"] == 1
        and replayed["soc_wh"] == checkpoints[1]["soc_wh"]
        and replayed["settled_milli"] == checkpoints[1]["settled_milli"]
        and replayed["dr_cap_wh"] is None
        and replayed["carbon_g"] == 0)
    if not replay_ok:
        problems.append("M1 schema v1 checkpoint did not replay under v2")

    report = {
        "milestones": sorted(nodes),
        "dag_acyclic": acyclic,
        "topological_order": visited,
        "checkpoints": ["checkpoints/m%d" % n for n in (1, 2, 3, 4)],
        "trace_entries": len(trace),
        "m1_v1_checkpoint_replay": replayed,
        "replay_ok": replay_ok,
        "problems": problems,
        "passed": not problems,
    }
    print("milestones passed=%s acyclic=%s trace=%d replay_ok=%s" % (
        report["passed"], acyclic, len(trace), replay_ok))
    for problem in problems:
        print("problem: %s" % problem)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
