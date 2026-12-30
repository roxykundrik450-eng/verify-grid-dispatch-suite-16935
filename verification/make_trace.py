"""Regenerate milestones/trace.jsonl from timed checkpoint replays.

Each milestone entry is measured by running that checkpoint verify
script in this tree. Token counts are character estimates: input from
the instruction and checkpoint files the replay reads, output from
the verify script result line.
"""

import datetime
import json
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def estimate_tokens(text):
    return max(1, len(text) // 4)


def main():
    with open(os.path.join(ROOT, "instruction.md"),
              encoding="utf-8") as handle:
        instruction = handle.read()
    entries = []
    for number in (1, 2, 3, 4):
        milestone_id = "M%d" % number
        checkpoint_rel = "checkpoints/m%d/checkpoint.json" % number
        with open(os.path.join(ROOT, checkpoint_rel),
                  encoding="utf-8") as handle:
            checkpoint_text = handle.read()
        script = os.path.join(ROOT, "checkpoints", "m%d" % number,
                              "verify.py")
        started = time.monotonic()
        result = subprocess.run([sys.executable, script], cwd=ROOT,
                                capture_output=True, text=True)
        wait_ms = int((time.monotonic() - started) * 1000)
        if result.returncode != 0:
            sys.stderr.write(result.stdout + result.stderr)
            return 1
        entries.append({
            "timestamp": datetime.datetime.now(
                datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "wait_ms": wait_ms,
            "input_tokens": estimate_tokens(instruction + checkpoint_text),
            "output_tokens": estimate_tokens(result.stdout),
            "milestone_id": milestone_id,
            "note": "checkpoint verify replay measured locally; token "
                    "counts are character estimates of the files read "
                    "and the verify output",
        })
        print("%s wait_ms=%d %s" % (milestone_id, wait_ms,
                                    result.stdout.strip()))
    trace_path = os.path.join(ROOT, "milestones", "trace.jsonl")
    with open(trace_path, "w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry) + "\n")
    print("trace entries %d written to milestones/trace.jsonl"
          % len(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
