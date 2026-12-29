# Dependency graph

    M1 fixtures and checker
     |
     v
    M2 schema v2 planner evolution
     |
     v
    M3 settlement, replay, behavior suite
     |
     v
    M4 mutation run, trial, audit, packaging

Module dependencies inside the package follow the same direction:
ingest feeds the planner, the checker validates independently of the
planner, settlement consumes only checked plans, and replay crosses
ingest, checker bounds and settlement state. The machine-readable
graph with estimates and checkpoint paths is `DAG.json`.
