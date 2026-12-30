"""Command line entrypoint for the dispatch workspace.

Usage from the repository root:

    PYTHONPATH=src python3 -m grid_dispatch plan fixtures/day_seed_16935.json
    PYTHONPATH=src python3 -m grid_dispatch settle day.json plan.json
    PYTHONPATH=src python3 -m grid_dispatch check day.json plan.json
    PYTHONPATH=src python3 -m grid_dispatch replay checkpoint.json day.json
    PYTHONPATH=src python3 -m grid_dispatch forecast day.json
    PYTHONPATH=src python3 -m grid_dispatch summary day.json plan.json

All input and output is JSON. The check command exits nonzero and
prints every violation when a plan breaks the contract.
"""

import argparse
import json
import sys

from .audit import AuditTrail
from .checker import validate_plan
from .forecast import summarize_forecast
from .ingest import normalize_day
from .metrics import plan_metrics
from .planner import plan_day
from .replay import replay_checkpoint
from .http_service import serve as serve_http
from .serialization import day_fingerprint, dumps_pretty
from .service import dispatch_day, health_probe
from .settlement import settle


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _emit(payload):
    sys.stdout.write(dumps_pretty(payload))


def _build_parser():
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
    forecast_parser = sub.add_parser("forecast",
                                     help="summarize a forecast day")
    forecast_parser.add_argument("day")
    summary_parser = sub.add_parser("summary",
                                    help="metrics for a finished plan")
    summary_parser.add_argument("day")
    summary_parser.add_argument("plan")
    serve_parser = sub.add_parser("serve", help="serve the HTTP API")
    serve_parser.add_argument("--host", default="0.0.0.0")
    serve_parser.add_argument("--port", type=int, default=8080)
    sub.add_parser("health", help="probe Postgres and Redis")
    return parser


def main(argv=None):
    """Run one dispatch command and return its exit code."""
    args = _build_parser().parse_args(argv)
    trail = AuditTrail(actor="cli")
    if args.command == "plan":
        day = _load(args.day)
        plan = dispatch_day(day)["plan"]
        trail.append("plan", {"day": day_fingerprint(day),
                              "totals": plan["totals"]})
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
    if args.command == "forecast":
        day = normalize_day(_load(args.day), require_full_day=False)
        _emit(summarize_forecast(day))
        return 0
    if args.command == "serve":
        return serve_http(args.host, args.port)
    if args.command == "health":
        report = health_probe()
        _emit(report)
        return 0 if report["status"] == "ok" else 1
    if args.command == "summary":
        day = normalize_day(_load(args.day), require_full_day=False)
        _emit(plan_metrics(day, _load(args.plan)))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
