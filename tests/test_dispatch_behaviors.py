"""Behavior tests for the microgrid dispatch evolution.

The oracle is the independent checker plus direct assertions on the
plan rows, so a planner cannot pass by agreeing with itself. The same
suite must fail on the schema v1 starter and pass on both the reference
and the alternative implementation.
"""

import copy
import json
import os
import subprocess
import tempfile
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grid_dispatch import (  # noqa: E402
    generate_day,
    normalize_day,
    plan_day,
    replay_checkpoint,
    replan,
    settle,
    validate_plan,
)

BASE_CONFIG = {
    "battery_capacity_wh": 10000,
    "min_soc_wh": 1000,
    "reserve_wh": 1000,
    "initial_soc_wh": 6000,
    "max_charge_wh": 3000,
    "max_discharge_wh": 3000,
    "feeder_cap_wh": 6000,
    "ramp_wh": 3000,
    "initial_grid_wh": 3000,
    "carbon_cap_g": 1000000,
    "dr_start": -1,
    "dr_end": -1,
    "dr_cap_wh": None,
}


def make_day(specs, **config_overrides):
    config = dict(BASE_CONFIG)
    config.update(config_overrides)
    intervals = []
    for index, spec in enumerate(specs):
        row = {
            "index": index,
            "load_wh": 4000,
            "solar_wh": 0,
            "price_milli_per_kwh": 150,
            "carbon_g_per_kwh": 400,
            "dr_cap_wh": None,
        }
        row.update(spec)
        intervals.append(row)
    return {"schema_version": 2, "config": config, "intervals": intervals}


def manual_plan():
    rows = []
    for index in range(2):
        rows.append({
            "index": index, "grid_wh": 4000, "battery_wh": 0,
            "soc_wh": 6000, "curtailed_wh": 0, "spill_wh": 0,
            "carbon_g": 1600, "cost_milli": 600,
        })
    return {
        "schema_version": 2,
        "intervals": rows,
        "curtailments": [],
        "totals": {"grid_wh": 8000, "carbon_g": 3200,
                   "cost_milli": 1200, "curtailed_wh": 0},
    }


def codes(violations):
    return [v.split(":")[0] for v in violations]


class FixtureAndIngestTests(unittest.TestCase):
    def test_fixture_is_deterministic_96_intervals(self):
        day = generate_day()
        self.assertEqual(day, generate_day())
        self.assertEqual(96, len(day["intervals"]))
        self.assertEqual(list(range(96)),
                         [r["index"] for r in day["intervals"]])
        self.assertNotEqual(day["intervals"],
                            generate_day(seed=7)["intervals"])

    def test_fixture_has_dr_window_and_reserve(self):
        config = generate_day()["config"]
        self.assertLess(config["dr_start"], config["dr_end"])
        self.assertLess(config["dr_cap_wh"], config["feeder_cap_wh"])
        self.assertGreater(config["reserve_wh"], 0)
        self.assertGreater(config["carbon_cap_g"], 0)

    def test_normalize_upgrades_v1_day_with_defaults(self):
        raw = {
            "schema_version": 1,
            "config": {k: BASE_CONFIG[k] for k in (
                "battery_capacity_wh", "min_soc_wh", "initial_soc_wh",
                "max_charge_wh", "max_discharge_wh", "feeder_cap_wh")},
            "intervals": [{"index": 0, "load_wh": 3000, "solar_wh": 500}],
        }
        day = normalize_day(raw, require_full_day=False)
        self.assertEqual(2, day["schema_version"])
        self.assertEqual(1, day["upgraded_from_schema_version"])
        self.assertEqual(0, day["config"]["reserve_wh"])
        self.assertGreater(day["config"]["carbon_cap_g"], 10 ** 11)
        self.assertIsNone(day["intervals"][0]["dr_cap_wh"])
        self.assertEqual(0, day["intervals"][0]["carbon_g_per_kwh"])
        self.assertEqual([], validate_plan(day, plan_day(day)))

    def test_normalize_rejects_duplicate_index(self):
        day = make_day([{}, {}])
        day["intervals"][1]["index"] = 0
        with self.assertRaisesRegex(ValueError, "duplicate"):
            normalize_day(day, require_full_day=False)

    def test_normalize_rejects_negative_load(self):
        with self.assertRaises(ValueError):
            normalize_day(make_day([{"load_wh": -1}]),
                          require_full_day=False)

    def test_normalize_rejects_boolean_energy(self):
        with self.assertRaises(ValueError):
            normalize_day(make_day([{"load_wh": True}]),
                          require_full_day=False)

    def test_normalize_rejects_short_full_day(self):
        with self.assertRaises(ValueError):
            normalize_day(make_day([{}, {}]))

    def test_normalize_accepts_full_day_and_rejects_95(self):
        day = generate_day()
        self.assertEqual(96, len(normalize_day(day)["intervals"]))
        day["intervals"] = day["intervals"][:95]
        with self.assertRaises(ValueError):
            normalize_day(day)

    def test_normalize_rejects_unknown_schema(self):
        day = make_day([{}])
        day["schema_version"] = 3
        with self.assertRaises(ValueError):
            normalize_day(day, require_full_day=False)

    def test_normalize_rejects_reserve_above_capacity(self):
        with self.assertRaises(ValueError):
            normalize_day(make_day([{}], reserve_wh=9500),
                          require_full_day=False)

    def test_normalize_sorts_intervals(self):
        day = make_day([{"load_wh": 1000}, {"load_wh": 2000}])
        day["intervals"].reverse()
        normalized = normalize_day(day, require_full_day=False)
        self.assertEqual([1000, 2000],
                         [r["load_wh"] for r in normalized["intervals"]])


class PlannerBehaviorTests(unittest.TestCase):
    def test_standard_day_plan_is_valid(self):
        day = generate_day()
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        self.assertLessEqual(plan["totals"]["curtailed_wh"], 1000)
        self.assertLessEqual(plan["totals"]["carbon_g"],
                             day["config"]["carbon_cap_g"])

    def test_standard_day_respects_dr_reserve_and_ramp(self):
        day = generate_day()
        config = day["config"]
        plan = plan_day(day)
        floor = config["min_soc_wh"] + config["reserve_wh"]
        previous = config["initial_grid_wh"]
        for row in plan["intervals"]:
            self.assertGreaterEqual(row["soc_wh"], floor)
            self.assertLessEqual(row["soc_wh"],
                                 config["battery_capacity_wh"])
            self.assertLessEqual(abs(row["grid_wh"] - previous),
                                 config["ramp_wh"])
            if config["dr_start"] <= row["index"] < config["dr_end"]:
                self.assertLessEqual(row["grid_wh"], config["dr_cap_wh"])
            previous = row["grid_wh"]

    def test_standard_day_energy_balance_and_totals(self):
        day = generate_day()
        plan = plan_day(day)
        for source, row in zip(day["intervals"], plan["intervals"]):
            net = source["load_wh"] - source["solar_wh"]
            self.assertEqual(
                net,
                row["grid_wh"] + row["battery_wh"]
                + row["curtailed_wh"] - row["spill_wh"])
        for key in ("grid_wh", "carbon_g", "cost_milli", "curtailed_wh"):
            self.assertEqual(plan["totals"][key],
                             sum(r[key] for r in plan["intervals"]))

    def test_mild_day_needs_no_curtailment(self):
        day = generate_day()
        for row in day["intervals"]:
            row["load_wh"] = row["load_wh"] * 55 // 100
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        self.assertEqual(0, plan["totals"]["curtailed_wh"])
        self.assertEqual([], plan["curtailments"])

    def test_solar_surplus_charges_battery_exactly(self):
        day = make_day([{"load_wh": 1000, "solar_wh": 5000}],
                       initial_grid_wh=0)
        row = plan_day(day)["intervals"][0]
        self.assertEqual(0, row["grid_wh"])
        self.assertEqual(-3000, row["battery_wh"])
        self.assertEqual(9000, row["soc_wh"])
        self.assertEqual(1000, row["spill_wh"])
        self.assertEqual(0, row["curtailed_wh"])

    def test_battery_covers_load_above_feeder_cap(self):
        day = make_day([{"load_wh": 9000}], initial_grid_wh=6000)
        plan = plan_day(day)
        row = plan["intervals"][0]
        self.assertEqual(6000, row["grid_wh"])
        self.assertEqual(3000, row["battery_wh"])
        self.assertEqual(3000, row["soc_wh"])
        self.assertEqual(0, row["curtailed_wh"])
        self.assertEqual([], validate_plan(day, plan))

    def test_reserve_floor_limits_discharge_and_records_curtailment(self):
        day = make_day([{"load_wh": 12000}], initial_grid_wh=6000,
                       initial_soc_wh=3500)
        plan = plan_day(day)
        row = plan["intervals"][0]
        self.assertEqual(2000, row["soc_wh"])
        self.assertEqual(4500, row["curtailed_wh"])
        self.assertEqual(
            [{"index": 0, "curtailed_wh": 4500, "reason": "feeder_cap"}],
            plan["curtailments"])
        self.assertEqual([], validate_plan(day, plan))

    def test_dr_window_caps_grid_and_names_reason(self):
        day = make_day([{"load_wh": 6000}] * 6, initial_grid_wh=6000,
                       initial_soc_wh=10000, ramp_wh=6000,
                       dr_start=2, dr_end=4, dr_cap_wh=2000)
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        for row in plan["intervals"][2:4]:
            self.assertLessEqual(row["grid_wh"], 2000)
        reasons = [r["reason"] for r in plan["curtailments"]]
        self.assertIn("demand_response_cap", reasons)
        # Window end is exclusive: grid recovers right after it.
        self.assertGreater(plan["intervals"][4]["grid_wh"], 2000)

    def test_carbon_cap_binds_and_curtailment_is_explicit(self):
        day = make_day([{"load_wh": 5000, "carbon_g_per_kwh": 500}] * 4,
                       initial_grid_wh=5000, carbon_cap_g=4000)
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        self.assertLessEqual(plan["totals"]["carbon_g"], 4000)
        self.assertGreater(plan["totals"]["curtailed_wh"], 0)
        self.assertTrue(plan["curtailments"])
        for record in plan["curtailments"]:
            self.assertTrue(record["reason"])

    def test_ramp_limit_holds_across_load_step(self):
        specs = [{"load_wh": 2000}] * 3 + [{"load_wh": 9000}] * 3
        day = make_day(specs, initial_grid_wh=2000, ramp_wh=1500,
                       feeder_cap_wh=9000)
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        previous = 2000
        for row in plan["intervals"]:
            self.assertLessEqual(abs(row["grid_wh"] - previous), 1500)
            previous = row["grid_wh"]

    def test_infeasible_feeder_yields_records_not_invalid_plan(self):
        day = make_day([{"load_wh": 8000}] * 4, feeder_cap_wh=2500,
                       initial_grid_wh=2500, initial_soc_wh=2000)
        plan = plan_day(day)
        self.assertEqual([], validate_plan(day, plan))
        self.assertEqual(4, len(plan["curtailments"]))
        self.assertTrue(all(r["reason"] == "feeder_cap"
                            for r in plan["curtailments"]))
        self.assertEqual(plan["totals"]["curtailed_wh"],
                         sum(r["curtailed_wh"]
                             for r in plan["curtailments"]))

    def test_plan_is_deterministic(self):
        day = generate_day()
        self.assertEqual(plan_day(day), plan_day(copy.deepcopy(day)))

    def test_replan_is_idempotent(self):
        day = generate_day()
        first = plan_day(day)
        self.assertEqual(first, replan(day, first))
        self.assertEqual(first, replan(day, replan(day, first)))

    def test_replan_after_forecast_revision_stays_valid(self):
        day = generate_day()
        first = plan_day(day)
        revised = copy.deepcopy(day)
        for row in revised["intervals"][60:84]:
            row["load_wh"] += 700
        second = replan(revised, first)
        self.assertEqual([], validate_plan(revised, second))
        self.assertNotEqual(first["totals"], second["totals"])

    def test_replan_rejects_bad_previous_plan(self):
        with self.assertRaises(ValueError):
            replan(generate_day(), previous_plan="stale")


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.day = make_day([{}, {}], initial_grid_wh=4000)

    def test_manual_valid_plan_passes(self):
        self.assertEqual([], validate_plan(self.day, manual_plan()))

    def test_checker_names_feeder_violation(self):
        plan = manual_plan()
        plan["intervals"][0]["grid_wh"] = 7000
        self.assertIn("feeder_cap",
                      codes(validate_plan(self.day, plan)))

    def test_checker_names_dr_violation(self):
        day = make_day([{}, {}], initial_grid_wh=4000,
                       dr_start=0, dr_end=2, dr_cap_wh=3000)
        self.assertIn("demand_response_cap",
                      codes(validate_plan(day, manual_plan())))

    def test_checker_names_ramp_violation(self):
        day = make_day([{}, {}], initial_grid_wh=4000, ramp_wh=1000)
        plan = manual_plan()
        plan["intervals"][1]["grid_wh"] = 1000
        self.assertIn("ramp_limit", codes(validate_plan(day, plan)))

    def test_checker_names_reserve_violation(self):
        day = make_day([{"load_wh": 9000}], initial_grid_wh=4500,
                       max_discharge_wh=5000)
        plan = {
            "schema_version": 2,
            "intervals": [{
                "index": 0, "grid_wh": 4500, "battery_wh": 4500,
                "soc_wh": 1500, "curtailed_wh": 0, "spill_wh": 0,
                "carbon_g": 1800, "cost_milli": 675,
            }],
            "curtailments": [],
            "totals": {"grid_wh": 4500, "carbon_g": 1800,
                       "cost_milli": 675, "curtailed_wh": 0},
        }
        self.assertIn("reserve_floor", codes(validate_plan(day, plan)))

    def test_checker_names_soc_evolution_violation(self):
        plan = manual_plan()
        plan["intervals"][0]["soc_wh"] = 5999
        self.assertIn("soc_evolution",
                      codes(validate_plan(self.day, plan)))

    def test_checker_names_energy_balance_violation(self):
        plan = manual_plan()
        plan["intervals"][0]["spill_wh"] = 1
        self.assertIn("energy_balance",
                      codes(validate_plan(self.day, plan)))

    def test_checker_names_cost_and_carbon_value_violations(self):
        plan = manual_plan()
        plan["intervals"][0]["cost_milli"] = 401
        plan["intervals"][1]["carbon_g"] = 1601
        found = codes(validate_plan(self.day, plan))
        self.assertIn("cost_value", found)
        self.assertIn("carbon_value", found)

    def test_checker_names_carbon_cap_violation(self):
        day = make_day([{}, {}], initial_grid_wh=4000, carbon_cap_g=1000)
        self.assertIn("carbon_cap",
                      codes(validate_plan(day, manual_plan())))

    def test_checker_names_totals_mismatch(self):
        plan = manual_plan()
        plan["totals"]["cost_milli"] += 1
        self.assertIn("totals_mismatch",
                      codes(validate_plan(self.day, plan)))

    def test_checker_requires_curtailment_records(self):
        plan = manual_plan()
        row = plan["intervals"][0]
        row["grid_wh"] = 3900
        row["curtailed_wh"] = 100
        row["carbon_g"] = 1560
        row["cost_milli"] = 585
        plan["totals"] = {"grid_wh": 7900, "carbon_g": 3160,
                          "cost_milli": 1185, "curtailed_wh": 100}
        self.assertIn("curtailment_records_mismatch",
                      codes(validate_plan(self.day, plan)))

    def test_checker_names_discharge_limit(self):
        day = make_day([{"load_wh": 7500}], initial_grid_wh=4000)
        plan = {
            "schema_version": 2,
            "intervals": [{
                "index": 0, "grid_wh": 4000, "battery_wh": 3500,
                "soc_wh": 2500, "curtailed_wh": 0, "spill_wh": 0,
                "carbon_g": 1600, "cost_milli": 600,
            }],
            "curtailments": [],
            "totals": {"grid_wh": 4000, "carbon_g": 1600,
                       "cost_milli": 600, "curtailed_wh": 0},
        }
        self.assertIn("discharge_limit", codes(validate_plan(day, plan)))

    def test_checker_names_index_order_and_schema(self):
        plan = manual_plan()
        plan["schema_version"] = 1
        plan["intervals"][0]["index"] = 1
        found = codes(validate_plan(self.day, plan))
        self.assertIn("schema_version", found)
        self.assertIn("index_order", found)


class SettlementAndReplayTests(unittest.TestCase):
    def test_settlement_reconciles_standard_day(self):
        day = generate_day()
        plan = plan_day(day)
        result = settle(day, plan)
        self.assertTrue(result["balanced"])
        self.assertEqual(0, result["difference_milli"])
        self.assertEqual(plan["totals"]["cost_milli"], result["cost_milli"])
        self.assertEqual(96, len(result["lines"]))
        self.assertEqual(result["cost_milli"],
                         sum(line["cost_milli"] for line in result["lines"]))

    def test_settlement_integer_floor_rounding_exact(self):
        day = make_day(
            [{"load_wh": 1500, "price_milli_per_kwh": 333,
              "carbon_g_per_kwh": 333}],
            initial_grid_wh=1500, initial_soc_wh=10000,
            max_charge_wh=0, max_discharge_wh=0)
        result = settle(day, plan_day(day))
        self.assertEqual(499, result["cost_milli"])
        self.assertEqual(499, result["carbon_g"])
        self.assertEqual(1500, result["grid_wh"])

    def test_settlement_refuses_tampered_plan(self):
        day = generate_day()
        plan = plan_day(day)
        plan["totals"]["cost_milli"] += 5
        with self.assertRaises(ValueError):
            settle(day, plan)

    def test_settlement_refuses_dr_violating_plan(self):
        day = make_day([{}, {}], initial_grid_wh=4000,
                       dr_start=0, dr_end=2, dr_cap_wh=3000)
        with self.assertRaises(ValueError):
            settle(day, manual_plan())

    def test_replay_v1_checkpoint_under_v2(self):
        checkpoint = {"schema_version": 1, "soc_wh": 9000, "grid_wh": 4000,
                      "interval_index": 40, "settled_milli": 12345}
        replayed = replay_checkpoint(checkpoint, generate_day())
        self.assertEqual(2, replayed["schema_version"])
        self.assertEqual(1, replayed["replayed_from_schema_version"])
        self.assertEqual(9000, replayed["soc_wh"])
        self.assertEqual(12345, replayed["settled_milli"])
        self.assertIsNone(replayed["dr_cap_wh"])
        self.assertEqual(0, replayed["carbon_g"])
        self.assertEqual(3000, replayed["reserve_wh"])

    def test_replay_v2_checkpoint_preserves_carbon(self):
        checkpoint = {"schema_version": 2, "soc_wh": 9000, "grid_wh": 4000,
                      "interval_index": 40, "settled_milli": 100,
                      "carbon_g": 777, "dr_cap_wh": 4600}
        replayed = replay_checkpoint(checkpoint, generate_day())
        self.assertEqual(777, replayed["carbon_g"])
        self.assertEqual(4600, replayed["dr_cap_wh"])

    def test_replay_rejects_unknown_schema_and_negatives(self):
        base = {"soc_wh": 9000, "grid_wh": 4000, "interval_index": 1,
                "settled_milli": 0}
        with self.assertRaises(ValueError):
            replay_checkpoint(dict(base, schema_version=3))
        with self.assertRaises(ValueError):
            replay_checkpoint(dict(base, schema_version=1, soc_wh=-1))
        with self.assertRaises(ValueError):
            replay_checkpoint({"schema_version": 1, "soc_wh": 9000})

    def test_replay_rejects_soc_below_reserve_floor(self):
        checkpoint = {"schema_version": 1, "soc_wh": 4000, "grid_wh": 4000,
                      "interval_index": 40, "settled_milli": 0}
        with self.assertRaises(ValueError):
            replay_checkpoint(checkpoint, generate_day())


class SweepTests(unittest.TestCase):
    """Seeded sweeps: the contract must hold across the envelope,
    not only on the one shipped fixture."""

    def test_seed_sweep_twenty_days_all_valid(self):
        for seed in range(20):
            day = generate_day(seed=seed)
            plan = plan_day(day)
            self.assertEqual([], validate_plan(day, plan), "seed %d" % seed)
            config = day["config"]
            floor = config["min_soc_wh"] + config["reserve_wh"]
            for row in plan["intervals"]:
                self.assertGreaterEqual(row["soc_wh"], floor)
                if config["dr_start"] <= row["index"] < config["dr_end"]:
                    self.assertLessEqual(row["grid_wh"],
                                         config["dr_cap_wh"])
            self.assertTrue(settle(day, plan)["balanced"])

    def test_load_factor_sweep_stays_valid(self):
        for factor in (70, 85, 100, 115, 130):
            day = generate_day()
            for row in day["intervals"]:
                row["load_wh"] = row["load_wh"] * factor // 100
            plan = plan_day(day)
            self.assertEqual([], validate_plan(day, plan),
                             "factor %d" % factor)
            self.assertEqual(
                plan["totals"]["curtailed_wh"],
                sum(r["curtailed_wh"] for r in plan["curtailments"]))

    def test_carbon_cap_sweep_never_exceeds_cap(self):
        for cap in (60000, 90000, 120000, 160000, 205000):
            day = generate_day()
            day["config"]["carbon_cap_g"] = cap
            plan = plan_day(day)
            self.assertEqual([], validate_plan(day, plan), "cap %d" % cap)
            self.assertLessEqual(plan["totals"]["carbon_g"], cap)

    def test_dr_cap_sweep_respects_window(self):
        for cap in (2500, 3500, 4600, 6000):
            day = generate_day()
            day["config"]["dr_cap_wh"] = cap
            plan = plan_day(day)
            self.assertEqual([], validate_plan(day, plan), "cap %d" % cap)
            for row in plan["intervals"][72:78]:
                self.assertLessEqual(row["grid_wh"], cap)

    def test_forecast_revision_sweep_replan_valid_and_idempotent(self):
        base = generate_day()
        first = plan_day(base)
        for delta in (-1000, -400, 400, 1000, 1500):
            revised = copy.deepcopy(base)
            for row in revised["intervals"][56:88]:
                row["load_wh"] = max(0, row["load_wh"] + delta)
            second = replan(revised, first)
            self.assertEqual([], validate_plan(revised, second),
                             "delta %d" % delta)
            self.assertEqual(second, replan(revised, second))

    def test_checkpoint_replay_roundtrip_v1_to_v2(self):
        day = generate_day()
        v1 = {"schema_version": 1, "soc_wh": 11000, "grid_wh": 4600,
              "interval_index": 72, "settled_milli": 41230}
        upgraded = replay_checkpoint(v1, day)
        again = replay_checkpoint(upgraded, day)
        self.assertEqual(2, again["schema_version"])
        self.assertEqual(11000, again["soc_wh"])
        self.assertEqual(41230, again["settled_milli"])
        self.assertEqual(upgraded["carbon_g"], again["carbon_g"])


class CliTests(unittest.TestCase):
    """The command line entrypoint is part of the shipped workspace."""

    def run_cli(self, *argv):
        root = os.path.abspath(os.path.join(
            os.path.dirname(__file__), ".."))
        env = dict(os.environ)
        env["PYTHONPATH"] = os.path.join(root, "src")
        return subprocess.run(
            [sys.executable, "-m", "grid_dispatch"] + list(argv),
            cwd=root, env=env, capture_output=True, text=True)

    def test_cli_plan_totals_for_seeded_day(self):
        result = self.run_cli(
            "plan", "environment/fixtures/day_seed_16935.json",
            "--totals-only")
        self.assertEqual(0, result.returncode, result.stderr)
        totals = json.loads(result.stdout)
        self.assertEqual(0, totals["curtailed_wh"])
        self.assertLessEqual(totals["carbon_g"], 205000)
        self.assertGreater(totals["grid_wh"], 300000)

    def test_cli_check_accepts_reference_plan_and_rejects_tampered(self):
        day = generate_day()
        plan = plan_day(day)
        with tempfile.TemporaryDirectory() as tmp:
            day_path = os.path.join(tmp, "day.json")
            plan_path = os.path.join(tmp, "plan.json")
            with open(day_path, "w", encoding="utf-8") as handle:
                json.dump(day, handle)
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            ok = self.run_cli("check", day_path, plan_path)
            self.assertEqual(0, ok.returncode, ok.stderr)
            self.assertTrue(json.loads(ok.stdout)["valid"])
            plan["intervals"][72]["grid_wh"] = 8200
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            bad = self.run_cli("check", day_path, plan_path)
            self.assertEqual(1, bad.returncode)
            self.assertFalse(json.loads(bad.stdout)["valid"])

    def test_cli_settle_and_replay_roundtrip(self):
        day = generate_day()
        plan = plan_day(day)
        with tempfile.TemporaryDirectory() as tmp:
            day_path = os.path.join(tmp, "day.json")
            plan_path = os.path.join(tmp, "plan.json")
            with open(day_path, "w", encoding="utf-8") as handle:
                json.dump(day, handle)
            with open(plan_path, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            settled = self.run_cli("settle", day_path, plan_path)
            self.assertEqual(0, settled.returncode, settled.stderr)
            self.assertTrue(json.loads(settled.stdout)["balanced"])
        replayed = self.run_cli(
            "replay", "examples/checkpoint_v1.json",
            "environment/fixtures/day_seed_16935.json")
        self.assertEqual(0, replayed.returncode, replayed.stderr)
        payload = json.loads(replayed.stdout)
        self.assertEqual(2, payload["schema_version"])
        self.assertEqual(41230, payload["settled_milli"])


if __name__ == "__main__":
    unittest.main()
