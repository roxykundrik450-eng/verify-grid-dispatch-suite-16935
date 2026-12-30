-- Reporting views and the schema v1 to v2 migration notes as DDL.
-- Version 1 checkpoints carried no carbon or demand-response fields.
-- The columns added below carry explicit defaults, matching the
-- defaults the replay code fills when it reads an older checkpoint.

ALTER TABLE checkpoints
    ADD COLUMN IF NOT EXISTS carbon_g BIGINT NOT NULL DEFAULT 0;
ALTER TABLE checkpoints
    ADD COLUMN IF NOT EXISTS dr_cap_wh INTEGER;
ALTER TABLE checkpoints
    ADD COLUMN IF NOT EXISTS reserve_wh INTEGER NOT NULL DEFAULT 0;
ALTER TABLE forecast_intervals
    ADD COLUMN IF NOT EXISTS carbon_g_per_kwh INTEGER NOT NULL DEFAULT 0;
ALTER TABLE forecast_intervals
    ADD COLUMN IF NOT EXISTS dr_cap_wh INTEGER;

CREATE OR REPLACE VIEW plan_curtailment_by_reason AS
SELECT plan_id, reason, SUM(curtailed_wh) AS curtailed_wh,
       COUNT(*) AS intervals
FROM curtailments
GROUP BY plan_id, reason;

CREATE OR REPLACE VIEW daily_settlement_totals AS
SELECT d.id AS day_id, d.seed, p.id AS plan_id,
       s.grid_wh, s.carbon_g, s.cost_milli, s.curtailed_wh,
       s.balanced, s.difference_milli
FROM dispatch_days d
JOIN dispatch_plans p ON p.day_id = d.id
JOIN settlements s ON s.plan_id = p.id;

CREATE OR REPLACE VIEW battery_health_latest AS
SELECT DISTINCT ON (plan_id) plan_id, throughput_wh,
       equivalent_full_cycles_milli, capacity_fade_wh, health_bp,
       recorded_at
FROM battery_cycles
ORDER BY plan_id, recorded_at DESC;

CREATE OR REPLACE VIEW demand_response_intervals AS
SELECT day_id, interval_index, load_wh, solar_wh, dr_cap_wh,
       load_wh - solar_wh AS net_wh
FROM forecast_intervals
WHERE dr_cap_wh IS NOT NULL;
