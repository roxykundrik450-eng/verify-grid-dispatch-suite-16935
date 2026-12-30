"""Static container contract check for the live compose stack.

Where Docker is available the host runs the real build and the
verify service. This check proves the parts that must hold either
way: the pinned base image, the lock file install, the exact copy
list, the five compose services with healthchecks on an internal
bridge network, and the dockerignore boundary. Reports can go to
--out-dir so read-only runs leave the tree untouched.
"""

import argparse
import json
import os
import re
import sys

FORBIDDEN = ("tests", "solution", "checkpoints", "audit",
             "verification", "milestones")
EXPECTED_COPIES = ["requirements.lock", "src/", "db/init/",
                   "fixtures/", "instruction.md"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="")
    parser.add_argument("--log", default="")
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    problems = []
    lines = []

    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as fh:
        dockerfile = fh.read()
    base = re.search(r"^FROM (\S+)$", dockerfile, re.M)
    if not base or base.group(1) != "python:3.12.8-slim-bookworm":
        problems.append("base image is not python:3.12.8-slim-bookworm")
    else:
        lines.append("base image pinned: %s" % base.group(1))
    if "PYTHONDONTWRITEBYTECODE=1" not in dockerfile:
        problems.append("Dockerfile misses PYTHONDONTWRITEBYTECODE=1")
    if "PYTHONUNBUFFERED=1" not in dockerfile:
        problems.append("Dockerfile misses PYTHONUNBUFFERED=1")
    if "pip install --no-cache-dir -r requirements.lock" in dockerfile:
        lines.append("drivers installed from requirements.lock")
    else:
        problems.append("Dockerfile does not install requirements.lock")
    copies = re.findall(r"^COPY (\S+) (\S+)$", dockerfile, re.M)
    sources = [source for source, _dest in copies]
    if sources != EXPECTED_COPIES:
        problems.append("COPY list is %s, expected %s"
                        % (sources, EXPECTED_COPIES))
    for source in sources:
        clean = source.rstrip("/")
        if clean.split("/")[0] in FORBIDDEN:
            problems.append("Dockerfile copies grading artifact %s"
                            % source)
        if not os.path.exists(os.path.join(root, clean)):
            problems.append("COPY source missing: %s" % source)
        else:
            lines.append("copy source exists: %s" % source)

    with open(os.path.join(root, "docker-compose.yml"),
              encoding="utf-8") as fh:
        compose = fh.read()
    for needle, label in (
            ("db:", "db service"),
            ("cache:", "cache service"),
            ("api:", "api service"),
            ("solve:", "solve service"),
            ("verify:", "verify service"),
            ("postgres:16.4-alpine", "postgres image pin"),
            ("redis:7.2-alpine", "redis image pin"),
            ("dockerfile: Dockerfile", "root Dockerfile build"),
            ("./db/init:/docker-entrypoint-initdb.d:ro",
             "sql init mount"),
            ("pg_isready", "postgres healthcheck"),
            ("redis-cli", "redis healthcheck"),
            ("/health", "api healthcheck"),
            ("condition: service_healthy", "healthy dependency gate"),
            ("driver: bridge", "bridge network driver"),
            ("internal: true", "internal network isolation"),
            ("PGHOST: db", "verify postgres host"),
            ("REDIS_HOST: cache", "verify redis host"),
            ("API_BASE_URL: http://api:8080", "verify api url"),
            ('REQUIRE_LIVE_INFRA: "1"', "live infra required"),
            ("cpus: 2.0", "cpu cap"),
            ("mem_limit: 4g", "memory cap")):
        if needle not in compose:
            problems.append("compose missing %s" % label)
        else:
            lines.append("compose has %s" % label)
    if "network_mode: none" in compose:
        problems.append("compose isolates a service with "
                        "network_mode none")
    if "ports:" in compose:
        problems.append("compose publishes ports outside the internal "
                        "network")
    solve_block = compose.split("  solve:")[1].split("  verify:")[0] \
        if "  solve:" in compose and "  verify:" in compose else ""
    for forbidden in ("tests/", "solution/", "audit/"):
        if forbidden in solve_block:
            problems.append("solve service mounts %s" % forbidden)
    lines.append("solve mounts only starting source and fixtures")

    with open(os.path.join(root, ".dockerignore"), encoding="utf-8") as fh:
        ignored = {line.strip() for line in fh if line.strip()}
    for name in FORBIDDEN:
        if name not in ignored:
            problems.append(".dockerignore does not exclude %s" % name)
    lines.append("dockerignore excludes grading tree")

    report = {"passed": not problems, "problems": problems,
              "checks": lines,
              "docker_build": "run by the host where docker exists"}
    for line in lines:
        print(line)
    for problem in problems:
        print("problem: %s" % problem)
    print("container check passed=%s" % report["passed"])
    out = args.out
    log = args.log
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        out = out or os.path.join(args.out_dir, "container_check.json")
        log = log or os.path.join(args.out_dir, "container_check.log")
    if out:
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    if log:
        with open(log, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
            for problem in problems:
                handle.write("problem: %s\n" % problem)
            handle.write("container check passed=%s\n"
                         % report["passed"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
