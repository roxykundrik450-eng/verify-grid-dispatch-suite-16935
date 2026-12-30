"""Service wiring tests: runtime module coverage and HTTP behavior.

The oracle is independent arithmetic over the returned plan rows,
plus a trace of which package modules actually executed while the
service planned a day and answered HTTP requests. A module that is
only imported but never called shows up as uncovered here.
"""

import contextlib
import io
import json
import os
import sys
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from grid_dispatch.fixtures import generate_day, generate_scenario  # noqa: E402
from grid_dispatch.http_service import make_server  # noqa: E402
from grid_dispatch.service import dispatch_day, health_probe  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src", "grid_dispatch")


def assert_plan_respects_limits(case, day, plan):
    config = day["config"]
    floor_wh = config["min_soc_wh"] + config["reserve_wh"]
    previous_grid = config["initial_grid_wh"]
    soc = config["initial_soc_wh"]
    for source, row in zip(day["intervals"], plan["intervals"]):
        case.assertLessEqual(row["grid_wh"], config["feeder_cap_wh"])
        if config["dr_start"] <= row["index"] < config["dr_end"]:
            case.assertLessEqual(row["grid_wh"], config["dr_cap_wh"])
        case.assertLessEqual(abs(row["grid_wh"] - previous_grid),
                             config["ramp_wh"])
        soc = soc - row["battery_wh"]
        case.assertEqual(soc, row["soc_wh"])
        case.assertGreaterEqual(soc, floor_wh)
        case.assertEqual(
            source["load_wh"] - source["solar_wh"],
            row["grid_wh"] + row["battery_wh"] + row["curtailed_wh"]
            - row["spill_wh"])
        previous_grid = row["grid_wh"]
    case.assertLessEqual(plan["totals"]["carbon_g"],
                         config["carbon_cap_g"])


class ServiceRuntimeTests(unittest.TestCase):
    def test_dispatch_day_heatwave_respects_every_limit(self):
        day = generate_scenario("heatwave")
        result = dispatch_day(day, env={})
        self.assertEqual([], result["violations"])
        self.assertIsNotNone(result["settlement"])
        self.assertTrue(result["audit_chain_valid"])
        self.assertEqual("memory", result["cache"]["backend"])
        self.assertEqual(result["plan"]["totals"],
                         result["cache"]["round_trip_totals"])
        assert_plan_respects_limits(self, day, result["plan"])

    def test_health_probe_without_configured_servers(self):
        report = health_probe({})
        self.assertEqual("ok", report["status"])
        self.assertEqual("not_configured", report["postgres"])
        self.assertEqual("not_configured", report["redis"])

    def test_http_plan_and_health_over_tcp(self):
        server = make_server(
            "127.0.0.1", 0,
            dispatch_callback=lambda day: dispatch_day(day, env={}),
            health_callback=lambda: health_probe({}))
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/health" % port,
                    timeout=5) as response:
                self.assertEqual(200, response.status)
                self.assertEqual("ok", json.loads(response.read())
                                 ["status"])
            day = generate_scenario("heatwave")
            request = urllib.request.Request(
                "http://127.0.0.1:%d/plan" % port,
                data=json.dumps({"day": day}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=10) as response:
                result = json.loads(response.read())
            self.assertEqual([], result["violations"])
            assert_plan_respects_limits(self, day, result["plan"])
        finally:
            server.shutdown()
            server.server_close()

    def test_every_business_module_executes_at_runtime(self):
        executed = set()

        def tracer(frame, event, arg):
            filename = frame.f_code.co_filename
            if os.path.dirname(os.path.abspath(filename)) == SRC:
                executed.add(os.path.basename(filename))
            return tracer

        server = None
        thread = None
        previous = sys.gettrace()
        sys.settrace(tracer)
        try:
            from grid_dispatch.cli import main as cli_main

            with contextlib.redirect_stdout(io.StringIO()):
                cli_main(["plan",
                          os.path.join(ROOT, "fixtures",
                                       "day_seed_16935.json"),
                          "--totals-only"])
            dispatch_day(generate_day(), env={})
            server = make_server(
                "127.0.0.1", 0,
                dispatch_callback=lambda day: dispatch_day(day, env={}),
                health_callback=lambda: health_probe({}))
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            port = server.server_address[1]
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/health" % port,
                    timeout=5) as response:
                response.read()
            request = urllib.request.Request(
                "http://127.0.0.1:%d/plan" % port,
                data=json.dumps(
                    {"day": generate_day()}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
        finally:
            sys.settrace(previous)
            if server is not None:
                server.shutdown()
                server.server_close()
        modules = {name for name in os.listdir(SRC)
                   if name.endswith(".py")}
        uncovered = modules - executed - {"__main__.py", "__init__.py"}
        self.assertEqual(set(), uncovered)


if __name__ == "__main__":
    unittest.main()
