"""Static container contract check.

Where Docker is available run_all.sh also runs the real compose
build. This check proves the parts that must hold either way: the
pinned base image, every COPY source exists, no grading artifact is
copied into the solve image, the compose topology carries postgres and
redis with healthchecks on an internal network, the solve service
waits for both, resource caps hold, and the dockerignore file excludes the grading
tree from the build context.
"""

import argparse
import json
import os
import re
import sys

FORBIDDEN = ("tests", "solution", "checkpoints", "verification",
             "milestones")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="")
    parser.add_argument("--log", default="")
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
    copies = re.findall(r"^COPY (\S+) (\S+)$", dockerfile, re.M)
    if not copies:
        problems.append("Dockerfile copies nothing")
    for source, _dest in copies:
        clean = source.rstrip("/")
        if clean.split("/")[0] in FORBIDDEN:
            problems.append("Dockerfile copies grading artifact %s" % source)
        if not os.path.exists(os.path.join(root, clean)):
            problems.append("COPY source missing: %s" % source)
        else:
            lines.append("copy source exists: %s" % source)
    if "pip install" in dockerfile:
        problems.append("solve image installs packages at build time")
    else:
        lines.append("no package installs in solve image")

    with open(os.path.join(root, "docker-compose.yml"),
              encoding="utf-8") as fh:
        compose = fh.read()
    for needle, label in (
            ("solve:", "solve service"),
            ("postgres:", "postgres service"),
            ("redis:", "redis service"),
            ("postgres:16-alpine", "postgres image pin"),
            ("redis:7.2-alpine", "redis image pin"),
            ("dockerfile: Dockerfile", "root Dockerfile build"),
            ("./db/init:/docker-entrypoint-initdb.d:ro",
             "sql init mount"),
            ("pg_isready", "postgres healthcheck"),
            ("redis-cli", "redis healthcheck"),
            ("condition: service_healthy", "healthy dependency gate"),
            ("internal: true", "internal network isolation"),
            ("cpus: 2.0", "cpu cap"),
            ("mem_limit: 4g", "memory cap")):
        if needle not in compose:
            problems.append("compose missing %s" % label)
        else:
            lines.append("compose has %s" % label)
    if "ports:" in compose:
        problems.append("compose publishes ports outside the internal "
                        "network")
    for forbidden in ("/tests", "/solution", "/checkpoints",
                      "/verification"):
        if forbidden in compose:
            problems.append("compose references %s" % forbidden)

    with open(os.path.join(root, ".dockerignore"), encoding="utf-8") as fh:
        ignored = {line.strip() for line in fh if line.strip()}
    for name in FORBIDDEN:
        if name not in ignored:
            problems.append(".dockerignore does not exclude %s" % name)
    lines.append("dockerignore excludes grading tree")

    report = {"passed": not problems, "problems": problems,
              "checks": lines,
              "docker_build": "run by run_all.sh where docker exists"}
    for line in lines:
        print(line)
    for problem in problems:
        print("problem: %s" % problem)
    print("container check passed=%s" % report["passed"])
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    if args.log:
        with open(args.log, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
            for problem in problems:
                handle.write("problem: %s\n" % problem)
            handle.write("container check passed=%s\n" % report["passed"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
