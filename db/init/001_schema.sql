-- Dispatch platform schema, schema version 2.
-- Energy is watt-hours, money is milli-currency units, carbon is grams.
-- A dispatch day owns 96 forecast intervals. A plan belongs to one day
-- and owns one row per interval plus explicit curtailment records.
-- Settlement and audit rows hang off the plan they describe.

CREATE TABLE IF NOT EXISTS dispatch_days (
    id BIGSERIAL PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK (schema_version IN (1, 2)),
    seed BIGINT,
    config JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS forecast_intervals (
    day_id BIGINT NOT NULL REFERENCES dispatch_days (id) ON DELETE CASCADE,
    interval_index INTEGER NOT NULL CHECK (interval_index BETWEEN 0 AND 95),
    load_wh INTEGER NOT NULL CHECK (load_wh >= 0),
    solar_wh INTEGER NOT NULL CHECK (solar_wh >= 0),
    price_milli_per_kwh INTEGER NOT NULL CHECK (price_milli_per_kwh >= 0),
    carbon_g_per_kwh INTEGER NOT NULL CHECK (carbon_g_per_kwh >= 0),
    dr_cap_wh INTEGER CHECK (dr_cap_wh IS NULL OR dr_cap_wh >= 0),
    PRIMARY KEY (day_id, interval_index)
);

CREATE TABLE IF NOT EXISTS dispatch_plans (
    id BIGSERIAL PRIMARY KEY,
    day_id BIGINT NOT NULL REFERENCES dispatch_days (id) ON DELETE CASCADE,
    schema_version INTEGER NOT NULL CHECK (schema_version = 2),
    grid_wh BIGINT NOT NULL CHECK (grid_wh >= 0),
    carbon_g BIGINT NOT NULL CHECK (carbon_g >= 0),
    cost_milli BIGINT NOT NULL CHECK (cost_milli >= 0),
    curtailed_wh BIGINT NOT NULL CHECK (curtailed_wh >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS plan_rows (
    plan_id BIGINT NOT NULL REFERENCES dispatch_plans (id) ON DELETE CASCADE,
    interval_index INTEGER NOT NULL CHECK (interval_index BETWEEN 0 AND 95),
    grid_wh INTEGER NOT NULL CHECK (grid_wh >= 0),
    battery_wh INTEGER NOT NULL,
    soc_wh INTEGER NOT NULL CHECK (soc_wh >= 0),
    curtailed_wh INTEGER NOT NULL CHECK (curtailed_wh >= 0),
    spill_wh INTEGER NOT NULL CHECK (spill_wh >= 0),
    carbon_g INTEGER NOT NULL CHECK (carbon_g >= 0),
    cost_milli INTEGER NOT NULL CHECK (cost_milli >= 0),
    CHECK (curtailed_wh = 0 OR spill_wh = 0),
    PRIMARY KEY (plan_id, interval_index)
);

CREATE TABLE IF NOT EXISTS curtailments (
    plan_id BIGINT NOT NULL REFERENCES dispatch_plans (id) ON DELETE CASCADE,
    interval_index INTEGER NOT NULL CHECK (interval_index BETWEEN 0 AND 95),
    curtailed_wh INTEGER NOT NULL CHECK (curtailed_wh > 0),
    reason TEXT NOT NULL CHECK (reason IN (
        'feeder_cap', 'demand_response_cap', 'carbon_cap',
        'ramp_limit', 'battery_limit')),
    PRIMARY KEY (plan_id, interval_index)
);

CREATE TABLE IF NOT EXISTS settlements (
    id BIGSERIAL PRIMARY KEY,
    plan_id BIGINT NOT NULL REFERENCES dispatch_plans (id) ON DELETE CASCADE,
    grid_wh BIGINT NOT NULL CHECK (grid_wh >= 0),
    carbon_g BIGINT NOT NULL CHECK (carbon_g >= 0),
    cost_milli BIGINT NOT NULL CHECK (cost_milli >= 0),
    curtailed_wh BIGINT NOT NULL CHECK (curtailed_wh >= 0),
    balanced BOOLEAN NOT NULL,
    difference_milli BIGINT NOT NULL,
    CHECK (balanced = FALSE OR difference_milli = 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS settlement_lines (
    settlement_id BIGINT NOT NULL
        REFERENCES settlements (id) ON DELETE CASCADE,
    interval_index INTEGER NOT NULL CHECK (interval_index BETWEEN 0 AND 95),
    grid_wh INTEGER NOT NULL CHECK (grid_wh >= 0),
    carbon_g INTEGER NOT NULL CHECK (carbon_g >= 0),
    cost_milli INTEGER NOT NULL CHECK (cost_milli >= 0),
    PRIMARY KEY (settlement_id, interval_index)
);

CREATE TABLE IF NOT EXISTS checkpoints (
    id BIGSERIAL PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK (schema_version IN (1, 2)),
    soc_wh INTEGER NOT NULL CHECK (soc_wh >= 0),
    grid_wh INTEGER NOT NULL CHECK (grid_wh >= 0),
    interval_index INTEGER NOT NULL CHECK (interval_index BETWEEN 0 AND 95),
    settled_milli BIGINT NOT NULL CHECK (settled_milli >= 0),
    carbon_g BIGINT NOT NULL DEFAULT 0 CHECK (carbon_g >= 0),
    dr_cap_wh INTEGER CHECK (dr_cap_wh IS NULL OR dr_cap_wh >= 0),
    reserve_wh INTEGER NOT NULL DEFAULT 0 CHECK (reserve_wh >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_events (
    seq BIGINT PRIMARY KEY CHECK (seq >= 0),
    kind TEXT NOT NULL,
    actor TEXT NOT NULL,
    payload JSONB NOT NULL,
    prev_hash TEXT NOT NULL CHECK (char_length(prev_hash) = 64),
    entry_hash TEXT NOT NULL CHECK (char_length(entry_hash) = 64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS battery_cycles (
    id BIGSERIAL PRIMARY KEY,
    plan_id BIGINT NOT NULL REFERENCES dispatch_plans (id) ON DELETE CASCADE,
    throughput_wh BIGINT NOT NULL CHECK (throughput_wh >= 0),
    equivalent_full_cycles_milli BIGINT NOT NULL
        CHECK (equivalent_full_cycles_milli >= 0),
    capacity_fade_wh INTEGER NOT NULL CHECK (capacity_fade_wh >= 0),
    health_bp INTEGER NOT NULL CHECK (health_bp BETWEEN 0 AND 10000),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS forecast_intervals_day_idx
    ON forecast_intervals (day_id, interval_index);
CREATE INDEX IF NOT EXISTS dispatch_plans_day_idx
    ON dispatch_plans (day_id, created_at DESC);
CREATE INDEX IF NOT EXISTS plan_rows_plan_idx
    ON plan_rows (plan_id, interval_index);
CREATE INDEX IF NOT EXISTS curtailments_reason_idx
    ON curtailments (reason, interval_index);
CREATE INDEX IF NOT EXISTS settlements_plan_idx
    ON settlements (plan_id, created_at DESC);
CREATE INDEX IF NOT EXISTS checkpoints_created_idx
    ON checkpoints (created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS audit_events_kind_idx
    ON audit_events (kind, seq);
