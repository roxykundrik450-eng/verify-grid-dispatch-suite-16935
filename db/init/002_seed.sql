-- Seed rows for the rehearsal site. The config mirrors the seeded
-- forecast fixture so a fresh compose stack can plan, settle and
-- replay against known operating limits before any forecast arrives.

INSERT INTO dispatch_days (schema_version, seed, config)
VALUES (2, 16935, '{
    "battery_capacity_wh": 24000,
    "min_soc_wh": 2000,
    "reserve_wh": 3000,
    "initial_soc_wh": 14000,
    "max_charge_wh": 3200,
    "max_discharge_wh": 3200,
    "feeder_cap_wh": 8200,
    "ramp_wh": 2600,
    "initial_grid_wh": 4200,
    "carbon_cap_g": 205000,
    "dr_start": 72,
    "dr_end": 78,
    "dr_cap_wh": 4600
}'::jsonb)
ON CONFLICT DO NOTHING;

INSERT INTO checkpoints (
    schema_version, soc_wh, grid_wh, interval_index, settled_milli,
    carbon_g, dr_cap_wh, reserve_wh)
VALUES (1, 11000, 4600, 72, 41230, 0, NULL, 0);

INSERT INTO audit_events (seq, kind, actor, payload, prev_hash, entry_hash)
VALUES (
    0,
    'seed',
    'db-init',
    '{"site": "rehearsal", "seed": 16935}'::jsonb,
    repeat('0', 64),
    repeat('0', 63) || '1')
ON CONFLICT (seq) DO NOTHING;
