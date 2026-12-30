"""Platform module tests: storage, feeder, carbon, ledger, audit,
persistence adapters, cache, metrics, serialization and packaging.

These cover the production platform around the core dispatch
pipeline. The oracle for each module is a direct arithmetic or
structural assertion, so a module cannot pass by agreeing with
itself.
"""

import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grid_dispatch import generate_day, plan_day  # noqa: E402
from grid_dispatch.audit import AuditTrail, verify_chain  # noqa: E402
from grid_dispatch.cache_store import (  # noqa: E402
    PlanCache, connect_redis, day_cache_key)
from grid_dispatch.carbon import (  # noqa: E402
    CarbonBudget, ceiling_for_budget_wh, pacing_budget_g)
from grid_dispatch.config import (  # noqa: E402
    config_problems, config_summary, dr_window, usable_capacity_wh,
    with_defaults)
from grid_dispatch.curtailment import (  # noqa: E402
    CurtailmentLedger, binding_reason, ledger_from_records)
from grid_dispatch.demand_response import (  # noqa: E402
    cap_for_interval, event_summary, future_need_wh, window_contains)
from grid_dispatch.errors import DispatchError, IngestError, fail  # noqa: E402
from grid_dispatch.feeder import (  # noqa: E402
    effective_cap_wh, feeder_summary, ramp_bounds_wh,
    reachable_ceiling_wh)
from grid_dispatch.fixtures import (  # noqa: E402
    generate_scenario, generate_week, v1_day)
from grid_dispatch.forecast import (  # noqa: E402
    apply_revision, net_series, peak_interval, summarize_forecast)
from grid_dispatch.metrics import compare_plans, plan_metrics  # noqa: E402
from grid_dispatch.postgres_store import (  # noqa: E402
    PostgresStore, interval_rows, parse_dsn, plan_row_tuples)
from grid_dispatch.serialization import (  # noqa: E402
    checksum, day_fingerprint, envelope, loads_checked, open_envelope)
from grid_dispatch.storage import (  # noqa: E402
    BatteryState, capacity_fade_wh, degradation_report,
    equivalent_full_cycles_milli, health_bp, ramp_limited_battery)
from grid_dispatch.units import (  # noqa: E402
    ceil_div, clamp_int, energy_balance_residual, interval_label,
    percent_bp)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CONFIG = generate_day()["config"]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


class UnitsAndConfigTests(unittest.TestCase):
    def test_unit_helpers_exact(self):
        self.assertEqual(3, clamp_int(9, 0, 3))
        self.assertEqual(0, clamp_int(-2, 0, 3))
        self.assertEqual(4, ceil_div(7, 2))
        self.assertEqual(2500, percent_bp(1, 4))
        self.assertEqual(0, percent_bp(5, 0))
        self.assertEqual(0, energy_balance_residual(4000, 500, 0, 0, 4500))
        self.assertEqual("18:15", interval_label(73))
        self.assertEqual("00:00", interval_label(0))

    def test_config_defaults_and_summary(self):
        merged = with_defaults({"battery_capacity_wh": 10000,
                                "min_soc_wh": 1000})
        self.assertEqual(0, merged["reserve_wh"])
        self.assertGreater(merged["carbon_cap_g"], 10 ** 11)
        self.assertIsNone(dr_window(merged))
        self.assertEqual((72, 78), dr_window(CONFIG))
        self.assertEqual(19000, usable_capacity_wh(CONFIG))
        summary = config_summary(CONFIG)
        self.assertEqual(5000, summary["reserve_floor_wh"])
        self.assertEqual(4600, summary["dr_cap_wh"])

    def test_config_problems_named(self):
        self.assertEqual([], config_problems(CONFIG))
        bad = dict(CONFIG, reserve_wh=99999)
        self.assertIn("reserve floor exceeds battery capacity",
                      config_problems(bad))
        missing = dict(CONFIG)
        del missing["feeder_cap_wh"]
        self.assertTrue(any("feeder_cap_wh" in problem
                            for problem in config_problems(missing)))

    def test_error_types_are_value_errors(self):
        self.assertTrue(issubclass(IngestError, ValueError))
        with self.assertRaises(DispatchError):
            fail("ingest", "bad forecast")


class StorageTests(unittest.TestCase):
    def test_battery_charge_discharge_respect_floor_and_cap(self):
        state = BatteryState(CONFIG)
        self.assertEqual(14000, state.soc_wh)
        self.assertEqual(9000, state.available_discharge_wh)
        self.assertEqual(3200, state.discharge(99999))
        self.assertEqual(10800, state.soc_wh)
        self.assertEqual(3200, state.charge(99999))
        self.assertEqual(14000, state.soc_wh)
        snapshot = state.snapshot()
        self.assertEqual(5000, snapshot["floor_wh"])
        self.assertEqual(6400, snapshot["throughput_wh"])

    def test_battery_apply_signed_rows(self):
        state = BatteryState(CONFIG)
        self.assertEqual(11000, state.apply(3000))
        self.assertEqual(13000, state.apply(-2000))

    def test_degradation_accounting(self):
        rows = [{"battery_wh": 12000}, {"battery_wh": -12000}]
        self.assertEqual(1000, equivalent_full_cycles_milli(48000, 24000))
        self.assertGreater(capacity_fade_wh(48000000, 24000), 0)
        self.assertLess(health_bp(48000000, 24000), 10000)
        report = degradation_report(rows, CONFIG)
        self.assertEqual(24000, report["throughput_wh"])
        self.assertEqual(12000, report["charge_wh"])
        self.assertEqual(12000, report["discharge_wh"])

    def test_battery_ramp_limit(self):
        self.assertEqual(1500, ramp_limited_battery(1000, 3000, 500))
        self.assertEqual(500, ramp_limited_battery(1000, -3000, 500))
        self.assertEqual(3000, ramp_limited_battery(1000, 3000, None))


class FeederCarbonDrTests(unittest.TestCase):
    def test_feeder_caps_and_ramp_bounds(self):
        self.assertEqual(4600, effective_cap_wh(CONFIG, 4600))
        self.assertEqual(8200, effective_cap_wh(CONFIG, None))
        self.assertEqual((1600, 6800), ramp_bounds_wh(4200, 2600, 8200))
        caps = [8200, 8200, 4600, 4600]
        self.assertEqual(7200, reachable_ceiling_wh(caps, 1, 2600))
        self.assertEqual(4600, reachable_ceiling_wh(caps, 2, 2600))

    def test_carbon_pacing_budget(self):
        self.assertEqual(2000, pacing_budget_g(96000, 96))
        self.assertEqual(500, pacing_budget_g(500, 1))
        self.assertEqual(5000, ceiling_for_budget_wh(2000, 400))
        self.assertIsNone(ceiling_for_budget_wh(2000, 0))
        budget = CarbonBudget(205000)
        self.assertEqual(1680, budget.spend(4200, 400))
        self.assertEqual(205000 - 1680, budget.left_g)
        self.assertTrue(budget.summary()["within_cap"])

    def test_demand_response_window_and_need(self):
        day = generate_day()
        self.assertTrue(window_contains(CONFIG, 72))
        self.assertTrue(window_contains(CONFIG, 77))
        self.assertFalse(window_contains(CONFIG, 78))
        row = dict(day["intervals"][72])
        self.assertEqual(4600, cap_for_interval(CONFIG, row))
        row["dr_cap_wh"] = 3000
        self.assertEqual(3000, cap_for_interval(CONFIG, row))
        self.assertGreater(future_need_wh(day, 0), 0)
        self.assertEqual(0, future_need_wh(day, 90))
        summary = event_summary(day)
        self.assertTrue(summary["active"])
        self.assertEqual(6, summary["intervals"])


class LedgerAuditForecastTests(unittest.TestCase):
    def test_curtailment_ledger_grouping(self):
        ledger = CurtailmentLedger()
        ledger.add(3, 500, "feeder_cap")
        ledger.add(4, 0, "feeder_cap")
        ledger.add(5, 700, "carbon_cap")
        self.assertEqual(1200, ledger.total_wh())
        self.assertEqual({"feeder_cap": 500, "carbon_cap": 700},
                         ledger.by_reason())
        rebuilt = ledger_from_records(ledger.records())
        self.assertEqual(ledger.records(), rebuilt.records())
        with self.assertRaises(ValueError):
            ledger.add(6, 10, "unknown_reason")

    def test_binding_reason_names_tightest_limit(self):
        self.assertEqual("demand_response_cap", binding_reason(
            4600, 4600, 4600, None, 8200, 6000, 2600))
        self.assertEqual("carbon_cap", binding_reason(
            3000, 8200, None, 3000, 8200, 4000, 2600))
        self.assertEqual("feeder_cap", binding_reason(
            8200, 8200, None, None, 8200, 7000, 2600))
        self.assertEqual("ramp_limit", binding_reason(
            6800, 8200, None, None, 8200, 4200, 2600))
        self.assertEqual("battery_limit", binding_reason(
            4000, 8200, None, None, 8200, 4200, 2600))

    def test_audit_chain_verifies_and_detects_edits(self):
        trail = AuditTrail(actor="test")
        trail.append("plan", {"totals": {"grid_wh": 10}})
        trail.append("settlement", {"cost_milli": 5})
        entries = trail.entries()
        self.assertTrue(verify_chain(entries))
        entries[0]["payload"]["totals"]["grid_wh"] = 11
        self.assertFalse(verify_chain(entries))
        self.assertEqual(2, trail.summary()["entries"])

    def test_forecast_helpers_and_revision(self):
        day = generate_day()
        self.assertEqual(96, len(net_series(day)))
        peak = peak_interval(day)
        self.assertGreaterEqual(peak["load_wh"] - peak["solar_wh"], 6000)
        revised = apply_revision(day, 56, 88, 700)
        self.assertEqual(day["intervals"][60]["load_wh"] + 700,
                         revised["intervals"][60]["load_wh"])
        self.assertEqual(day["intervals"][10]["load_wh"],
                         revised["intervals"][10]["load_wh"])
        summary = summarize_forecast(day)
        self.assertEqual(96, summary["intervals"])
        self.assertGreater(summary["solar_wh"], 0)

    def test_scenarios_week_and_v1_shape(self):
        mild = generate_scenario("mild")
        standard = generate_day()
        self.assertLess(mild["intervals"][80]["load_wh"],
                        standard["intervals"][80]["load_wh"])
        self.assertEqual(7, len(generate_week()))
        old = v1_day()
        self.assertEqual(1, old["schema_version"])
        self.assertNotIn("reserve_wh", old["config"])
        self.assertNotIn("carbon_g_per_kwh", old["intervals"][0])
        with self.assertRaises(ValueError):
            generate_scenario("unknown")


class PersistenceTests(unittest.TestCase):
    def test_parse_dsn_masks_password(self):
        parsed = parse_dsn("postgres://dispatch:secret@postgres:5432/dispatch")
        self.assertEqual("postgres", parsed["host"])
        self.assertEqual(5432, parsed["port"])
        self.assertEqual("dispatch", parsed["database"])
        self.assertTrue(parsed["password_set"])
        self.assertNotIn("secret", json.dumps(parsed))
        with self.assertRaises(ValueError):
            parse_dsn("mysql://dispatch@localhost/dispatch")

    def test_postgres_store_writes_in_transactions(self):
        day = generate_day()
        plan = plan_day(day)
        connection = RecordingConnection()
        store = PostgresStore(connection)
        day_id = store.save_day(day, json.dumps(day["config"]))
        plan_id = store.save_plan(day_id, plan)
        store.save_settlement(plan_id, {
            "grid_wh": 1, "carbon_g": 2, "cost_milli": 3,
            "curtailed_wh": 0, "balanced": True, "difference_milli": 0})
        checkpoint_id = store.save_checkpoint({
            "schema_version": 2, "soc_wh": 9000, "grid_wh": 4000,
            "interval_index": 40, "settled_milli": 100,
            "carbon_g": 7, "dr_cap_wh": 4600, "reserve_wh": 3000})
        self.assertEqual(1, day_id)
        self.assertEqual(1, plan_id)
        self.assertEqual(1, checkpoint_id)
        self.assertEqual(4, connection.commits)
        self.assertEqual(0, connection.rollbacks)
        sql_text = " ".join(connection.cursor_obj.statements)
        self.assertIn("INSERT INTO dispatch_days", sql_text)
        self.assertIn("INSERT INTO plan_rows", sql_text)
        self.assertIn("INSERT INTO curtailments", sql_text)
        self.assertEqual(96, len(interval_rows(1, day)))
        self.assertEqual(96, len(plan_row_tuples(1, plan)))

    def test_postgres_store_rolls_back_on_failure(self):
        connection = RecordingConnection(fail_on="dispatch_plans")
        store = PostgresStore(connection)
        with self.assertRaises(RuntimeError):
            store.save_plan(1, plan_day(generate_day()))
        self.assertEqual(1, connection.rollbacks)

    def test_cache_memory_ttl_without_configured_server(self):
        now = [100.0]
        cache = PlanCache(ttl_seconds=60, clock=lambda: now[0])
        day = generate_day()
        plan = plan_day(day)
        self.assertIsNone(cache.get(day))
        key = cache.put(day, plan)
        self.assertEqual(day_cache_key(day), key)
        self.assertEqual(plan["totals"], cache.get(day)["totals"])
        now[0] += 61
        self.assertIsNone(cache.get(day))
        cache.put(day, plan)
        cache.invalidate(day)
        self.assertIsNone(cache.get(day))
        self.assertEqual("memory", cache.stats()["backend"])
        self.assertFalse(cache.ping())
        self.assertTrue(callable(connect_redis))

    def test_serialization_envelope_roundtrip(self):
        payload = {"totals": {"grid_wh": 10}}
        wrapped = envelope(payload, "plan")
        self.assertEqual(payload, open_envelope(wrapped, "plan"))
        self.assertEqual(payload, loads_checked(json.dumps(wrapped), "plan"))
        wrapped["payload"]["totals"]["grid_wh"] = 11
        with self.assertRaises(ValueError):
            open_envelope(wrapped, "plan")
        self.assertEqual(16, len(day_fingerprint(generate_day())))
        self.assertEqual(64, len(checksum(payload)))


class RecordingCursor:
    def __init__(self, connection):
        self.connection = connection
        self.statements = connection.statements

    def execute(self, sql, params=None):
        self.statements.append(sql)
        if self.connection.fail_on and self.connection.fail_on in sql:
            raise RuntimeError("write failed")

    def executemany(self, sql, rows):
        self.statements.append(sql)
        self.connection.batches.append((sql, list(rows)))

    def fetchone(self):
        return (1,)

    def close(self):
        pass


class RecordingConnection:
    def __init__(self, fail_on=None):
        self.fail_on = fail_on
        self.statements = []
        self.batches = []
        self.commits = 0
        self.rollbacks = 0
        self.cursor_obj = RecordingCursor(self)

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


class MetricsAndPackagingTests(unittest.TestCase):
    def test_plan_metrics_and_compare(self):
        day = generate_day()
        plan = plan_day(day)
        metrics = plan_metrics(day, plan)
        self.assertEqual(96, metrics["intervals"])
        self.assertEqual(plan["totals"]["grid_wh"], metrics["grid_wh"])
        self.assertEqual(5000, metrics["reserve_floor_wh"])
        self.assertIn("throughput_wh", metrics["battery"])
        self.assertIn("peak_grid_wh", metrics["feeder"])
        deltas = compare_plans(day, plan, plan)
        self.assertTrue(all(value == 0 for value in deltas.values()))
        summary = feeder_summary(plan["intervals"], CONFIG)
        self.assertEqual(8200, summary["feeder_cap_wh"])

    def test_sql_init_scripts_cover_platform_tables(self):
        schema = read("db/init/001_schema.sql")
        for table in ("dispatch_days", "forecast_intervals",
                      "dispatch_plans", "plan_rows", "curtailments",
                      "settlements", "settlement_lines", "checkpoints",
                      "audit_events", "battery_cycles"):
            self.assertIn("CREATE TABLE IF NOT EXISTS %s" % table, schema)
        seed = read("db/init/002_seed.sql")
        self.assertIn("16935", seed)
        self.assertIn("INSERT INTO checkpoints", seed)
        views = read("db/init/003_views.sql")
        self.assertIn("CREATE OR REPLACE VIEW", views)
        self.assertIn("ADD COLUMN IF NOT EXISTS", views)

    def test_checkpoint_verify_scripts_run(self):
        for number in (1, 2, 3, 4):
            script = os.path.join(
                ROOT, "checkpoints", "m%d" % number, "verify.py")
            result = subprocess.run([sys.executable, script], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("M%d" % number, result.stdout)
            shell = os.path.join(
                ROOT, "checkpoints", "m%d" % number, "verify.sh")
            result = subprocess.run(["sh", shell], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)

    def test_source_tree_volume_and_module_count(self):
        src = os.path.join(ROOT, "src", "grid_dispatch")
        modules = [name for name in os.listdir(src)
                   if name.endswith(".py")
                   and os.path.getsize(os.path.join(src, name)) > 0]
        total = sum(os.path.getsize(os.path.join(src, name))
                    for name in modules)
        self.assertGreaterEqual(len(modules), 14)
        self.assertGreaterEqual(total, 55000)


if __name__ == "__main__":
    unittest.main()
