"""Runtime service that wires every dispatch module into one flow.

Acceptance is behavioral: a forecast day goes in, a checked plan,
settlement figures, metrics and audit records come out, and when the
environment names a Postgres host or a Redis host the same flow
persists to the real servers and reads the plan back from the real
cache. Connections opened here are closed in finally blocks so a
failed plan never leaks a socket into the next request.
"""

import os

from .audit import AuditTrail, verify_chain
from .cache_store import PlanCache, day_cache_key
from .carbon import CarbonBudget, projected_carbon_g
from .checker import validate_plan
from .config import config_problems, config_summary, with_defaults
from .curtailment import ledger_from_records
from .demand_response import event_summary
from .errors import DispatchError, error_record
from .feeder import feeder_summary
from .fixtures import clone_day
from .forecast import summarize_forecast
from .ingest import dr_cap_for, normalize_day
from .metrics import compare_plans, plan_metrics
from .planner import plan_day, replan
from .postgres_store import (PostgresStore, connect_postgres, parse_dsn,
                             ping_postgres)
from .cache_store import ping_redis
from .replay import replay_checkpoint
from .serialization import day_fingerprint, envelope, open_envelope
from .settlement import settle
from .storage import BatteryState, degradation_report
from .units import totals_for_rows


def health_probe(env=None):
    """Probe configured infrastructure with real round trips.

    Postgres answers SELECT 1 through pg8000 and Redis answers PING
    through redis-py. A service with no host in the environment is
    reported as not configured instead of being faked as healthy.
    """
    source = os.environ if env is None else env
    report = {"status": "ok", "postgres": "not_configured",
              "redis": "not_configured"}
    if source.get("PGHOST"):
        report["postgres"] = "ok" if ping_postgres(source) else "error"
    if source.get("REDIS_HOST"):
        report["redis"] = "ok" if ping_redis(source) else "error"
    if "error" in (report["postgres"], report["redis"]):
        report["status"] = "error"
    return report


def _persist(normalized, plan, settlement, checkpoint, trail, env):
    """Write day, plan and friends to Postgres, closing in finally."""
    connection = connect_postgres(env)
    store = PostgresStore(connection)
    try:
        day_id = store.save_day(normalized, normalized["config"])
        plan_id = store.save_plan(day_id, plan)
        settlement_id = None
        if settlement is not None:
            settlement_id = store.save_settlement(plan_id, settlement)
        checkpoint_id = store.save_checkpoint(checkpoint)
        audit_seq = store.record_audit_event(
            "plan", "service",
            {"day_id": day_id, "plan_id": plan_id,
             "totals": plan["totals"]})
        latest = store.latest_checkpoint()
        counts = store.table_counts()
        return {
            "day_id": day_id,
            "plan_id": plan_id,
            "settlement_id": settlement_id,
            "checkpoint_id": checkpoint_id,
            "audit_seq": audit_seq,
            "latest_checkpoint_soc_wh": latest["soc_wh"] if latest else None,
            "table_counts": counts,
            "audit_entries": len(trail.entries()),
        }
    finally:
        store.close()


def _cache_round_trip(normalized, plan, env):
    """Store and read back the plan, closing the Redis client."""
    cache = PlanCache.from_env(env)
    try:
        pinged = cache.ping() if env.get("REDIS_HOST") else False
        key = cache.put(normalized, plan)
        cached = cache.get(normalized)
        return {
            "backend": cache.stats()["backend"],
            "key": key,
            "expected_key": day_cache_key(normalized),
            "ping": pinged,
            "round_trip_totals": cached["totals"] if cached else None,
        }
    finally:
        cache.close()


def dispatch_day(day, env=None):
    """Plan one day end to end and return every operator artifact."""
    source = os.environ if env is None else env
    normalized = normalize_day(clone_day(day),
                               require_full_day=len(
                                   day.get("intervals", [])) == 96)
    merged_config = with_defaults(normalized["config"])
    problems = config_problems(merged_config)
    problem_records = [error_record(DispatchError(text))
                       for text in problems]
    config_check = error_record(DispatchError(
        "config checked: %d problems" % len(problems),
        code="config_ok" if not problems else "config_problems"))
    database_target = parse_dsn("postgres://%s@%s:%s/%s" % (
        source.get("PGUSER", "dispatch"),
        source.get("PGHOST", "localhost"),
        source.get("PGPORT", "5432"),
        source.get("PGDATABASE", "dispatch")))
    forecast = summarize_forecast(normalized)
    event = event_summary(normalized)
    first_row_cap = dr_cap_for(normalized, normalized["intervals"][0]) \
        if normalized["intervals"] else None

    plan = plan_day(normalized)
    replanned = replan(normalized, plan)
    violations = validate_plan(normalized, plan)
    settlement = settle(normalized, plan) if not violations else None

    metrics_day = dict(normalized)
    metrics_day["config"] = merged_config
    metrics = plan_metrics(metrics_day, plan)
    deltas = compare_plans(metrics_day, plan, replanned)
    ledger = ledger_from_records(plan.get("curtailments", []))
    battery = BatteryState(merged_config)
    for row in plan["intervals"]:
        battery.apply(row["battery_wh"])
    budget = CarbonBudget(merged_config["carbon_cap_g"])
    for source_row, row in zip(normalized["intervals"],
                               plan["intervals"]):
        budget.spend(row["grid_wh"], source_row["carbon_g_per_kwh"])
    projected = projected_carbon_g(
        normalized, [row["grid_wh"] for row in plan["intervals"]])

    last = plan["intervals"][-1] if plan["intervals"] else {
        "soc_wh": merged_config["initial_soc_wh"], "grid_wh": 0,
        "index": 0}
    checkpoint = {
        "schema_version": 2,
        "soc_wh": last["soc_wh"],
        "grid_wh": last["grid_wh"],
        "interval_index": min(last["index"], 95),
        "settled_milli": settlement["cost_milli"] if settlement else 0,
        "carbon_g": plan["totals"]["carbon_g"],
        "dr_cap_wh": merged_config.get("dr_cap_wh"),
        "reserve_wh": merged_config.get("reserve_wh", 0),
    }
    replayed = replay_checkpoint(checkpoint, normalized)

    trail = AuditTrail(actor="service")
    trail.append("plan", {"day": day_fingerprint(normalized),
                          "totals": plan["totals"],
                          "violations": violations})
    wrapped = envelope(plan, "plan")
    unwrapped_totals = open_envelope(wrapped, "plan")["totals"]

    result = {
        "schema_version": 2,
        "plan": plan,
        "violations": violations,
        "settlement": settlement,
        "metrics": metrics,
        "replan_deltas": deltas,
        "forecast": forecast,
        "demand_response": event,
        "first_interval_dr_cap_wh": first_row_cap,
        "config_summary": config_summary(merged_config),
        "config_problems": problem_records,
        "config_check": config_check,
        "database_target": database_target,
        "carbon": budget.summary(),
        "projected_carbon_g": projected,
        "feeder": feeder_summary(plan["intervals"], merged_config),
        "battery": battery.snapshot(),
        "degradation": degradation_report(plan["intervals"],
                                          merged_config),
        "curtailment_by_reason": ledger.by_reason(),
        "row_totals": totals_for_rows(plan["intervals"]),
        "checkpoint": checkpoint,
        "replayed_checkpoint": replayed,
        "audit": trail.summary(),
        "audit_chain_valid": verify_chain(trail.entries()),
        "envelope_totals": unwrapped_totals,
        "cache": _cache_round_trip(normalized, plan, source),
        "persistence": None,
    }
    if source.get("PGHOST"):
        result["persistence"] = _persist(
            normalized, plan, settlement, checkpoint, trail, source)
    return result
