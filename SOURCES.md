# Sources

No external sources were used. The scenario, code, tests, SQL and
fixtures are original and synthetic; see `PROVENANCE.md` for the full
statement, the SPDX dependency table and the AI training and
evaluation grant.

Fixture regeneration, from the repository root:

    PYTHONPATH=src python3 -c "import json; from grid_dispatch import generate_day; print(json.dumps(generate_day(), indent=2))"

That output is byte-identical to
`environment/fixtures/day_seed_16935.json` for the default seed.
