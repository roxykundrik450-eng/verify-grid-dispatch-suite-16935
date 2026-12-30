"""Real mutation testing against the behavior suite.

Each mutant is one semantic edit to the reference implementation,
applied in a disposable copy, and the full test suite runs against it.
A mutant is killed when the suite fails. The report records every
mutant, its outcome, the failing tests and the measured runtime.
"""

import argparse
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

SRC = "src/grid_dispatch/"

# id, file, original text, mutated text, intent
MUTANTS = [
    ("cost_divisor", SRC + "units.py",
     "return grid_wh * price_milli_per_kwh // 1000",
     "return grid_wh * price_milli_per_kwh // 999",
     "settlement cost rounding"),
    ("carbon_divisor", SRC + "units.py",
     "return grid_wh * carbon_g_per_kwh // 1000",
     "return grid_wh * carbon_g_per_kwh // 1001",
     "carbon accounting rounding"),
    ("reserve_floor_dropped", SRC + "units.py",
     'return config["min_soc_wh"] + config["reserve_wh"]',
     'return config["min_soc_wh"]',
     "spinning reserve floor"),
    ("reserve_floor_inverted", SRC + "units.py",
     'return config["min_soc_wh"] + config["reserve_wh"]',
     'return config["min_soc_wh"] - config["reserve_wh"]',
     "reserve sign"),
    ("full_day_length", SRC + "ingest.py",
     "if require_full_day and len(raw_intervals) != 96:",
     "if require_full_day and len(raw_intervals) != 95:",
     "96 interval day"),
    ("duplicate_index_accepted", SRC + "ingest.py",
     'raise IngestError("duplicate interval index %d" % index)',
     "pass",
     "duplicate index rejection"),
    ("boolean_energy_accepted", SRC + "ingest.py",
     "if isinstance(value, bool) or not isinstance(value, int):",
     "if not isinstance(value, int):",
     "boolean is not energy"),
    ("reserve_capacity_check", SRC + "ingest.py",
     'if config["min_soc_wh"] + config["reserve_wh"] \\\n'
     '            > config["battery_capacity_wh"]:',
     'if config["min_soc_wh"] + config["reserve_wh"] \\\n'
     '            < config["battery_capacity_wh"]:',
     "reserve fits battery"),
    ("dr_window_end_inclusive", SRC + "demand_response.py",
     'if config["dr_start"] <= row["index"] < config["dr_end"]:',
     'if config["dr_start"] <= row["index"] <= config["dr_end"]:',
     "demand-response window bounds"),
    ("v1_carbon_cap_default", SRC + "config.py",
     '"carbon_cap_g": 10 ** 12,',
     '"carbon_cap_g": 0,',
     "v1 upgrade carbon default"),
    ("interval_sort_reversed", SRC + "ingest.py",
     'intervals.sort(key=lambda row: row["index"])',
     'intervals.sort(key=lambda row: row["index"], reverse=True)',
     "interval ordering"),
    ("contiguous_index_check", SRC + "ingest.py",
     'if [row["index"] for row in intervals] != expected:',
     'if [row["index"] for row in intervals] == expected:',
     "contiguous indices"),
    ("feeder_ignores_dr_cap", SRC + "feeder.py",
     "        cap = min(cap, dr_cap_wh)",
     "        cap = cap",
     "planner demand-response cap"),
    ("carbon_pacing_removed", SRC + "carbon.py",
     "PACE_NUMERATOR = 2",
     "PACE_NUMERATOR = 200",
     "carbon budget pacing"),
    ("planner_ignores_carbon_ceiling", SRC + "planner.py",
     "        ceiling = min(ceiling, max(0, carbon_ceiling))",
     "        ceiling = ceiling",
     "planner carbon ceiling"),
    ("planner_discharge_ignores_floor", SRC + "planner.py",
     'discharge = min(config["max_discharge_wh"], soc_wh - floor_wh,',
     'discharge = min(config["max_discharge_wh"], soc_wh,',
     "discharge reserve floor"),
    ("planner_charge_ignores_capacity", SRC + "planner.py",
     'charge = min(-net_wh, config["max_charge_wh"],\n'
     '                         config["battery_capacity_wh"] - soc_wh)',
     'charge = min(-net_wh, config["max_charge_wh"],\n'
     '                         config["battery_capacity_wh"])',
     "charge capacity bound"),
    ("curtailed_formula", SRC + "planner.py",
     "curtailed_wh = max(0, net_wh - grid_wh - battery_wh)",
     "curtailed_wh = max(0, net_wh - grid_wh)",
     "curtailment arithmetic"),
    ("spill_formula", SRC + "planner.py",
     "spill_wh = max(0, grid_wh + battery_wh - net_wh)",
     "spill_wh = max(0, grid_wh - net_wh)",
     "spill arithmetic"),
    ("soc_update_sign", SRC + "storage.py",
     "        self.soc_wh = self.soc_wh - battery_wh",
     "        self.soc_wh = self.soc_wh + battery_wh",
     "state of charge evolution"),
    ("battery_available_ignores_floor", SRC + "storage.py",
     "        return max(0, self.soc_wh - self.floor_wh)",
     "        return max(0, self.soc_wh)",
     "battery reserve headroom"),
    ("degradation_fade_zeroed", SRC + "storage.py",
     "FADE_BP_PER_1000_CYCLES = 180",
     "FADE_BP_PER_1000_CYCLES = 0",
     "battery degradation accounting"),
    ("curtailment_records_suppressed", SRC + "planner.py",
     "        if curtailed_wh > 0:",
     "        if curtailed_wh > 1000000:",
     "explicit curtailment records"),
    ("ledger_total_off_by_one", SRC + "curtailment.py",
     'return sum(record["curtailed_wh"] for record in self._records)',
     'return sum(record["curtailed_wh"] for record in self._records) + 1',
     "curtailment ledger total"),
    ("replan_returns_stale", SRC + "planner.py",
     "    return plan_day(day)",
     "    return previous_plan if previous_plan is not None"
     " else plan_day(day)",
     "replan after revision"),
    ("checker_feeder_inverted", SRC + "checker.py",
     'if grid_wh > config["feeder_cap_wh"]:',
     'if grid_wh < config["feeder_cap_wh"]:',
     "checker feeder cap"),
    ("checker_dr_inverted", SRC + "checker.py",
     "if cap_wh is not None and grid_wh > cap_wh:",
     "if cap_wh is not None and grid_wh < cap_wh:",
     "checker demand-response cap"),
    ("checker_ramp_relaxed", SRC + "checker.py",
     'if abs(grid_wh - previous_grid_wh) > config["ramp_wh"]:',
     'if abs(grid_wh - previous_grid_wh) > config["ramp_wh"] * 10:',
     "checker ramp limit"),
    ("checker_reserve_relaxed", SRC + "checker.py",
     "        if soc_wh < floor_wh:",
     "        if soc_wh < 0:",
     "checker reserve floor"),
    ("checker_soc_evolution_inverted", SRC + "checker.py",
     'if row["soc_wh"] != soc_wh:',
     'if row["soc_wh"] == soc_wh:',
     "checker soc evolution"),
    ("checker_balance_inverted", SRC + "checker.py",
     'if grid_wh + battery_wh + row["curtailed_wh"] \\\n'
     '                - row["spill_wh"] != net_wh:',
     'if grid_wh + battery_wh + row["curtailed_wh"] \\\n'
     '                - row["spill_wh"] == net_wh:',
     "checker energy balance"),
    ("checker_carbon_cap_inverted", SRC + "checker.py",
     'if carbon_total_g > config["carbon_cap_g"]:',
     'if carbon_total_g < config["carbon_cap_g"]:',
     "checker carbon cap"),
    ("checker_totals_inverted", SRC + "checker.py",
     "if totals.get(key) != sum(",
     "if totals.get(key) == sum(",
     "checker totals"),
    ("checker_curtailment_records_inverted", SRC + "checker.py",
     "        if actual != expected:",
     "        if actual == expected:",
     "checker curtailment records"),
    ("checker_discharge_relaxed", SRC + "checker.py",
     'if battery_wh > config["max_discharge_wh"]:',
     'if battery_wh > config["max_discharge_wh"] * 2:',
     "checker discharge limit"),
    ("settlement_accepts_violations", SRC + "settlement.py",
     "    if violations:",
     "    if not violations:",
     "settlement refuses bad plans"),
    ("settlement_difference_inverted", SRC + "settlement.py",
     "    if difference_milli != 0:",
     "    if difference_milli == 0:",
     "settlement reconciliation"),
    ("settlement_balanced_false", SRC + "settlement.py",
     '        "balanced": True,',
     '        "balanced": False,',
     "settlement balanced flag"),
    ("replay_accepts_future_schema", SRC + "replay.py",
     "    if schema not in (1, 2):",
     "    if schema not in (1, 2, 3):",
     "replay schema gate"),
    ("replay_reserve_relaxed", SRC + "replay.py",
     'if values["soc_wh"] < soc_floor_wh(config):',
     'if values["soc_wh"] < 0:',
     "replay reserve floor"),
    ("replay_settled_zeroed", SRC + "replay.py",
     '        "settled_milli": values["settled_milli"],',
     '        "settled_milli": 0,',
     "replay preserves settled money"),
    ("replay_carbon_default", SRC + "replay.py",
     'carbon_g = checkpoint.get("carbon_g", 0)',
     'carbon_g = checkpoint.get("carbon_g", 999)',
     "replay v1 carbon default"),
    ("fixture_dr_cap_removed", SRC + "fixtures.py",
     '            "dr_cap_wh": 4600,',
     '            "dr_cap_wh": 8200,',
     "fixture demand-response cap"),
    ("fixture_reserve_removed", SRC + "fixtures.py",
     '            "reserve_wh": 3000,',
     '            "reserve_wh": 0,',
     "fixture spinning reserve"),
    ("audit_chain_unverified", SRC + "audit.py",
     'if entry.get("hash") != event_hash(previous, entry):',
     'if entry.get("hash") == event_hash(previous, entry):',
     "audit hash chain"),
    ("cache_ttl_inverted", SRC + "cache_store.py",
     "        if self.clock() >= expires_at:",
     "        if self.clock() < expires_at:",
     "plan cache expiry"),
    ("postgres_plan_row_table", SRC + "postgres_store.py",
     '"INSERT INTO plan_rows (plan_id, interval_index, grid_wh, "',
     '"INSERT INTO plan_row (plan_id, interval_index, grid_wh, "',
     "postgres plan row insert"),
    ("forecast_revision_sign", SRC + "forecast.py",
     'row["load_wh"] = max(0, row["load_wh"] + load_delta_wh)',
     'row["load_wh"] = max(0, row["load_wh"] - load_delta_wh)',
     "forecast revision direction"),
    ("envelope_checksum_inverted", SRC + "serialization.py",
     'if wrapped.get("checksum") != checksum(payload):',
     'if wrapped.get("checksum") == checksum(payload):',
     "serialization envelope integrity"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    started = time.monotonic()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        reference = harness.copy_tree(root, os.path.join(tmp, "reference"))
        harness.apply_patch(reference, "solution/reference.patch")
        for mutant_id, rel, old, new, intent in MUTANTS:
            work = harness.copy_tree(
                reference, os.path.join(tmp, "mutant-" + mutant_id))
            try:
                harness.replace_once(work, rel, old, new)
            except RuntimeError as error:
                results.append({"id": mutant_id, "file": rel,
                                "intent": intent, "status": "error",
                                "error": str(error)})
                print("%s ERROR %s" % (mutant_id, error))
                continue
            run = harness.run_tests(work)
            status = "killed" if run["exit_code"] != 0 else "survived"
            results.append({
                "id": mutant_id,
                "file": rel,
                "intent": intent,
                "status": status,
                "exit_code": run["exit_code"],
                "tests_run": run["tests_run"],
                "duration_seconds": run["duration_seconds"],
                "killing_tests": run["failed_tests"][:6],
            })
            print("%s %s exit=%d failed=%d" % (
                mutant_id, status, run["exit_code"],
                len(run["failed_tests"])))
    killed = sum(1 for r in results if r["status"] == "killed")
    total = len(results)
    report = {
        "mutants": results,
        "total": total,
        "killed": killed,
        "survived": [r["id"] for r in results if r["status"] == "survived"],
        "errors": [r["id"] for r in results if r["status"] == "error"],
        "kill_rate": round(killed / total, 4) if total else 0,
        "runtime_seconds": round(time.monotonic() - started, 3),
        "method": "semantic string mutants on the reference implementation, "
                  "full unittest suite per mutant in a disposable copy",
    }
    print("mutation kill rate %d/%d = %.1f%% in %.1fs" % (
        killed, total, 100.0 * report["kill_rate"],
        report["runtime_seconds"]))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    ok = (total >= 25 and report["kill_rate"] >= 0.90
          and not report["errors"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
