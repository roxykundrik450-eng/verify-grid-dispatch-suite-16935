"""Postgres persistence adapter for dispatch days, plans and audit.

The adapter speaks DB-API with percent parameters and takes any
connection object with cursor, commit and rollback, so production
wiring supplies the driver while offline work supplies a recording
double. SQL text lives here next to the schema in db/init, and every
write for one plan lands in a single transaction.
"""

from urllib.parse import unquote, urlparse

INSERT_DAY = (
    "INSERT INTO dispatch_days (schema_version, seed, config) "
    "VALUES (%s, %s, %s) RETURNING id"
)
INSERT_INTERVAL = (
    "INSERT INTO forecast_intervals (day_id, interval_index, load_wh, "
    "solar_wh, price_milli_per_kwh, carbon_g_per_kwh, dr_cap_wh) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s)"
)
INSERT_PLAN = (
    "INSERT INTO dispatch_plans (day_id, schema_version, grid_wh, "
    "carbon_g, cost_milli, curtailed_wh) VALUES (%s, %s, %s, %s, %s, %s) "
    "RETURNING id"
)
INSERT_PLAN_ROW = (
    "INSERT INTO plan_rows (plan_id, interval_index, grid_wh, "
    "battery_wh, soc_wh, curtailed_wh, spill_wh, carbon_g, cost_milli) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
)
INSERT_CURTAILMENT = (
    "INSERT INTO curtailments (plan_id, interval_index, curtailed_wh, "
    "reason) VALUES (%s, %s, %s, %s)"
)
INSERT_SETTLEMENT = (
    "INSERT INTO settlements (plan_id, grid_wh, carbon_g, cost_milli, "
    "curtailed_wh, balanced, difference_milli) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id"
)
INSERT_AUDIT = (
    "INSERT INTO audit_events (seq, kind, actor, payload, prev_hash, "
    "entry_hash) VALUES (%s, %s, %s, %s, %s, %s)"
)
INSERT_CHECKPOINT = (
    "INSERT INTO checkpoints (schema_version, soc_wh, grid_wh, "
    "interval_index, settled_milli, carbon_g, dr_cap_wh, reserve_wh) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id"
)
SELECT_LATEST_CHECKPOINT = (
    "SELECT schema_version, soc_wh, grid_wh, interval_index, "
    "settled_milli, carbon_g, dr_cap_wh, reserve_wh FROM checkpoints "
    "ORDER BY id DESC LIMIT 1"
)


def parse_dsn(dsn):
    """Split a postgres DSN into connection fields, password masked."""
    parsed = urlparse(dsn)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError("unsupported DSN scheme %r" % (parsed.scheme,))
    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
        "database": parsed.path.lstrip("/") or "dispatch",
        "user": unquote(parsed.username or "dispatch"),
        "password_set": bool(parsed.password),
    }


def interval_rows(day_id, day):
    """Parameter tuples for the forecast interval insert."""
    return [
        (day_id, row["index"], row["load_wh"], row["solar_wh"],
         row["price_milli_per_kwh"], row["carbon_g_per_kwh"],
         row["dr_cap_wh"])
        for row in day["intervals"]
    ]


def plan_row_tuples(plan_id, plan):
    """Parameter tuples for the plan row insert."""
    return [
        (plan_id, row["index"], row["grid_wh"], row["battery_wh"],
         row["soc_wh"], row["curtailed_wh"], row["spill_wh"],
         row["carbon_g"], row["cost_milli"])
        for row in plan["intervals"]
    ]


class PostgresStore:
    """Transactional writes for days, plans, settlements and audit."""

    def __init__(self, connection):
        self.connection = connection

    def _insert_returning_id(self, cursor, sql, params):
        cursor.execute(sql, params)
        row = cursor.fetchone()
        return row[0] if row else None

    def save_day(self, day, config_json):
        """Persist one forecast day with all of its intervals."""
        cursor = self.connection.cursor()
        try:
            day_id = self._insert_returning_id(
                cursor, INSERT_DAY,
                (day["schema_version"], day.get("seed"), config_json))
            cursor.executemany(INSERT_INTERVAL, interval_rows(day_id, day))
            self.connection.commit()
            return day_id
        except Exception:
            self.connection.rollback()
            raise

    def save_plan(self, day_id, plan):
        """Persist one plan with rows and curtailment records."""
        totals = plan["totals"]
        cursor = self.connection.cursor()
        try:
            plan_id = self._insert_returning_id(
                cursor, INSERT_PLAN,
                (day_id, plan["schema_version"], totals["grid_wh"],
                 totals["carbon_g"], totals["cost_milli"],
                 totals["curtailed_wh"]))
            cursor.executemany(INSERT_PLAN_ROW,
                               plan_row_tuples(plan_id, plan))
            cursor.executemany(
                INSERT_CURTAILMENT,
                [(plan_id, record["index"], record["curtailed_wh"],
                  record["reason"]) for record in plan["curtailments"]])
            self.connection.commit()
            return plan_id
        except Exception:
            self.connection.rollback()
            raise

    def save_settlement(self, plan_id, settlement):
        """Persist a balanced settlement header for one plan."""
        cursor = self.connection.cursor()
        try:
            settlement_id = self._insert_returning_id(
                cursor, INSERT_SETTLEMENT,
                (plan_id, settlement["grid_wh"], settlement["carbon_g"],
                 settlement["cost_milli"], settlement["curtailed_wh"],
                 settlement["balanced"], settlement["difference_milli"]))
            self.connection.commit()
            return settlement_id
        except Exception:
            self.connection.rollback()
            raise

    def record_audit(self, entry, payload_json):
        """Append one sealed audit entry to the audit table."""
        cursor = self.connection.cursor()
        cursor.execute(
            INSERT_AUDIT,
            (entry["seq"], entry["kind"], entry["actor"], payload_json,
             entry["prev_hash"], entry["hash"]))
        self.connection.commit()

    def save_checkpoint(self, checkpoint):
        """Persist a replayable dispatch checkpoint."""
        cursor = self.connection.cursor()
        try:
            checkpoint_id = self._insert_returning_id(
                cursor, INSERT_CHECKPOINT,
                (checkpoint["schema_version"], checkpoint["soc_wh"],
                 checkpoint["grid_wh"], checkpoint["interval_index"],
                 checkpoint["settled_milli"], checkpoint.get("carbon_g", 0),
                 checkpoint.get("dr_cap_wh"),
                 checkpoint.get("reserve_wh", 0)))
            self.connection.commit()
            return checkpoint_id
        except Exception:
            self.connection.rollback()
            raise

    def latest_checkpoint(self):
        """Most recent checkpoint as a mapping, or None when empty."""
        cursor = self.connection.cursor()
        cursor.execute(SELECT_LATEST_CHECKPOINT)
        row = cursor.fetchone()
        if row is None:
            return None
        fields = ("schema_version", "soc_wh", "grid_wh", "interval_index",
                  "settled_milli", "carbon_g", "dr_cap_wh", "reserve_wh")
        return dict(zip(fields, row))
