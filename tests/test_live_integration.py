"""Live infrastructure checks against real Postgres, Redis and HTTP.

These run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, which is
how the compose verify service invokes the suite. Offline runs skip
them because no server is configured there. Every assertion reads
state back through a native driver or a real TCP HTTP call, and the
plan itself is rechecked with arithmetic written in this file so a
planner that breaks reserve, ramp, demand-response or carbon rules
fails here even if its own checker stays quiet.
"""

import json
import os
import sys
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


def pg_connect():
    import pg8000.dbapi

    return pg8000.dbapi.connect(
        host=os.environ.get("PGHOST", "db"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "dispatch"),
        user=os.environ.get("PGUSER", "dispatch"),
        password=os.environ.get("PGPASSWORD", "dispatch-local-only"),
        timeout=10,
    )


def redis_connect():
    import redis

    return redis.Redis(
        host=os.environ.get("REDIS_HOST", "cache"),
        port=int(os.environ.get("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def api_base():
    return os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")


def http_json(path, payload=None):
    url = api_base() + path
    if payload is None:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, json.loads(response.read())
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.status, json.loads(response.read())


def count_rows(connection, table):
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM " + table)
        return cursor.fetchone()[0]
    finally:
        cursor.close()


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    def test_health_reports_real_postgres_and_redis(self):
        status, report = http_json("/health")
        self.assertEqual(200, status)
        self.assertEqual("ok", report["status"])
        self.assertEqual("ok", report["postgres"])
        self.assertEqual("ok", report["redis"])

    def test_plan_persists_rows_cache_and_http_contract(self):
        from grid_dispatch.fixtures import generate_scenario

        day = generate_scenario("heatwave")
        connection = pg_connect()
        client = redis_connect()
        try:
            self.assertTrue(client.ping())
            before = {table: count_rows(connection, table) for table in
                      ("dispatch_days", "forecast_intervals",
                       "dispatch_plans", "plan_rows", "settlements",
                       "checkpoints", "audit_events")}
            commands_before = client.info("stats")[
                "total_commands_processed"]

            status, result = http_json("/plan", {"day": day})
            self.assertEqual(200, status)
            plan = result["plan"]
            self.assertEqual([], result["violations"])
            self.assertIsNotNone(result["settlement"])
            self.assertTrue(result["settlement"]["balanced"])
            self.assertEqual(0, result["settlement"]["difference_milli"])

            config = day["config"]
            floor_wh = config["min_soc_wh"] + config["reserve_wh"]
            previous_grid = config["initial_grid_wh"]
            soc = config["initial_soc_wh"]
            for source, row in zip(day["intervals"], plan["intervals"]):
                self.assertLessEqual(row["grid_wh"],
                                     config["feeder_cap_wh"])
                if config["dr_start"] <= row["index"] < config["dr_end"]:
                    self.assertLessEqual(row["grid_wh"],
                                         config["dr_cap_wh"])
                self.assertLessEqual(
                    abs(row["grid_wh"] - previous_grid),
                    config["ramp_wh"])
                soc = soc - row["battery_wh"]
                self.assertEqual(soc, row["soc_wh"])
                self.assertGreaterEqual(soc, floor_wh)
                self.assertLessEqual(soc, config["battery_capacity_wh"])
                self.assertEqual(
                    source["load_wh"] - source["solar_wh"],
                    row["grid_wh"] + row["battery_wh"]
                    + row["curtailed_wh"] - row["spill_wh"])
                self.assertEqual(
                    row["grid_wh"] * source["carbon_g_per_kwh"] // 1000,
                    row["carbon_g"])
                previous_grid = row["grid_wh"]
            self.assertLessEqual(plan["totals"]["carbon_g"],
                                 config["carbon_cap_g"])
            for key in ("grid_wh", "carbon_g", "cost_milli",
                        "curtailed_wh"):
                self.assertEqual(
                    sum(row[key] for row in plan["intervals"]),
                    plan["totals"][key])

            after = {table: count_rows(connection, table)
                     for table in before}
            self.assertEqual(before["dispatch_days"] + 1,
                             after["dispatch_days"])
            self.assertEqual(before["forecast_intervals"] + 96,
                             after["forecast_intervals"])
            self.assertEqual(before["dispatch_plans"] + 1,
                             after["dispatch_plans"])
            self.assertEqual(before["plan_rows"] + 96,
                             after["plan_rows"])
            self.assertEqual(before["settlements"] + 1,
                             after["settlements"])
            self.assertEqual(before["checkpoints"] + 1,
                             after["checkpoints"])
            self.assertGreater(after["audit_events"],
                               before["audit_events"])

            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'plan_rows'")
                columns = {row[0] for row in cursor.fetchall()}
            finally:
                cursor.close()
            self.assertTrue({"plan_id", "interval_index", "grid_wh",
                             "soc_wh", "carbon_g"} <= columns)

            persistence = result["persistence"]
            self.assertIsNotNone(persistence)
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT COUNT(*) FROM plan_rows WHERE plan_id = %s",
                    (persistence["plan_id"],))
                self.assertEqual(96, cursor.fetchone()[0])
            finally:
                cursor.close()

            cache = result["cache"]
            self.assertEqual("redis", cache["backend"])
            self.assertTrue(cache["ping"])
            raw = client.get(cache["key"])
            self.assertIsNotNone(raw)
            self.assertEqual(plan["totals"], json.loads(raw)["totals"])
            ttl = client.ttl(cache["key"])
            self.assertGreater(ttl, 0)
            self.assertLessEqual(ttl, 900)
            self.assertTrue(client.sismember("dispatch:plan:index",
                                              cache["key"]))
            commands_after = client.info("stats")[
                "total_commands_processed"]
            self.assertGreater(commands_after, commands_before)

            probe_key = "dispatch:live-probe"
            client.setex(probe_key, 60, "ready")
            self.assertEqual("ready", client.get(probe_key))
            self.assertGreater(client.ttl(probe_key), 0)
            client.sadd("dispatch:live-probe-set", probe_key)
            self.assertTrue(client.sismember(
                "dispatch:live-probe-set", probe_key))
            client.delete(probe_key, "dispatch:live-probe-set")
            self.assertIsNone(client.get(probe_key))
        finally:
            client.close()
            connection.close()

    def test_http_check_and_replay_endpoints(self):
        from grid_dispatch.fixtures import generate_day

        day = generate_day()
        status, result = http_json("/plan", {"day": day})
        self.assertEqual(200, status)
        status, checked = http_json(
            "/check", {"day": day, "plan": result["plan"]})
        self.assertEqual(200, status)
        self.assertTrue(checked["valid"])
        self.assertEqual([], checked["violations"])
        status, replayed = http_json("/replay", {
            "checkpoint": result["checkpoint"], "day": day})
        self.assertEqual(200, status)
        self.assertEqual(result["checkpoint"]["soc_wh"],
                         replayed["soc_wh"])


if __name__ == "__main__":
    unittest.main()
