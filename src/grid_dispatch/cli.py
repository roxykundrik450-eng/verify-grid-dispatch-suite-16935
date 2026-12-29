"""Command line entrypoint for the dispatch workspace.

Usage from the repository root:

    PYTHONPATH=src python3 -m grid_dispatch plan environment/fixtures/day_seed_16935.json
    PYTHONPATH=src python3 -m grid_dispatch settle day.json plan.json
    PYTHONPATH=src python3 -m grid_dispatch check day.json plan.json
    PYTHONPATH=src python3 -m grid_dispatch replay checkpoint.json day.json

All input and output is JSON. The check command exits nonzero and
prints every violation when a plan breaks the contract.
"""

import argparse
import json
import sys

from .checker import validate_plan
from .planner import plan_day
from .replay import replay_checkpoint
from .settlement import settle


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _emit(payload):
    print(json.dumps(payload, indent=2, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="grid_dispatch")
    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan", help="plan one dispatch day")
    plan_parser.add_argument("day")
    plan_parser.add_argument("--totals-only", action="store_true")
    settle_parser = sub.add_parser("settle", help="settle a checked plan")
    settle_parser.add_argument("day")
    settle_parser.add_argument("plan")
    check_parser = sub.add_parser("check", help="validate a plan")
    check_parser.add_argument("day")
    check_parser.add_argument("plan")
    replay_parser = sub.add_parser("replay", help="replay a checkpoint")
    replay_parser.add_argument("checkpoint")
    replay_parser.add_argument("day", nargs="?")
    args = parser.parse_args(argv)

    if args.command == "plan":
        plan = plan_day(_load(args.day))
        _emit(plan["totals"] if args.totals_only else plan)
        return 0
    if args.command == "settle":
        _emit(settle(_load(args.day), _load(args.plan)))
        return 0
    if args.command == "check":
        violations = validate_plan(_load(args.day), _load(args.plan))
        _emit({"valid": not violations, "violations": violations})
        return 0 if not violations else 1
    if args.command == "replay":
        day = _load(args.day) if args.day else None
        _emit(replay_checkpoint(_load(args.checkpoint), day))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
