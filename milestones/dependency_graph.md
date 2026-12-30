# Dependency graph

    M1 fixtures and platform modules
     |
     v
    M2 schema v2 planner evolution
     |
     v
    M3 settlement, replay, behavior suite
     |
     v
    M4 mutation run, isolated replay, audit, packaging

Module dependencies inside the package follow the same direction:
ingest feeds the planner, storage, feeder, demand-response and carbon
modules bound what the planner may do, the checker validates
independently of the planner, settlement consumes only checked
plans, and replay crosses ingest, checker bounds and settlement
state. Audit, metrics, cache and Postgres persistence read finished
artifacts and never feed back into planning. The machine-readable
graph with estimates and checkpoint directory paths is `DAG.json`.
