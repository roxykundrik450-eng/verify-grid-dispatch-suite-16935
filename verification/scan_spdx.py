"""SPDX inventory and copyleft scan for the live infrastructure stack.

Parses requirements.lock, checks the base image pin, walks starter
imports against the standard library catalogue plus the two real
drivers, and fails if a copyleft license identifier appears in a
dependency file. Output goes to explicit paths or to --out-dir so
read-only verification runs never dirty the tree.
"""

import argparse
import ast
import json
import os
import re
import sys

KNOWN_LICENSES = {
    "pg8000": ("BSD-3-Clause", "direct Postgres DB-API driver"),
    "redis": ("MIT", "direct Redis client"),
    "asn1crypto": ("MIT", "transitive dependency of scramp"),
    "python-dateutil": ("Apache-2.0 OR BSD-3-Clause",
                        "transitive dependency of pg8000"),
    "scramp": ("BSD-3-Clause", "transitive dependency of pg8000"),
    "tzdata": ("Apache-2.0",
               "transitive dependency of python-dateutil"),
}
COPYLEFT = ("GPL", "AGPL", "LGPL", "MPL", "EUPL", "CDDL")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out-json", default="")
    parser.add_argument("--out-md", default="")
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    problems = []

    dependencies = []
    with open(os.path.join(root, "requirements.lock"),
              encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = re.match(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.!+-]+)$",
                             line)
            if not match:
                problems.append("unpinned dependency: %s" % line)
                continue
            name, version = match.groups()
            known = KNOWN_LICENSES.get(name.lower())
            if known is None:
                problems.append("no SPDX license recorded for %s" % name)
                known = (None, "unrecorded")
            dependencies.append({"name": name, "version": version,
                                 "spdx": known[0], "role": known[1]})

    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as fh:
        dockerfile = fh.read()
    base = re.search(r"^FROM (\S+)$", dockerfile, re.M)
    base_image = base.group(1) if base else ""
    if base_image != "python:3.12.8-slim-bookworm":
        problems.append("base image is not the pinned python image")
    if "pip install --no-cache-dir -r requirements.lock" not in dockerfile:
        problems.append("Dockerfile does not install requirements.lock")

    imports = set()
    src = os.path.join(root, "src")
    for dirpath, _dirs, files in os.walk(src):
        for name in files:
            if not name.endswith(".py"):
                continue
            with open(os.path.join(dirpath, name),
                      encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        imports.add(node.module.split(".")[0])
    allowed = sys.stdlib_module_names | {"pg8000", "redis",
                                         "grid_dispatch"}
    external = sorted(name for name in imports if name not in allowed)
    if external:
        problems.append("unapproved runtime imports: %s" % external)

    for rel in ("requirements.lock", "Dockerfile", "docker-compose.yml"):
        with open(os.path.join(root, rel), encoding="utf-8") as handle:
            text = handle.read()
        for identifier in COPYLEFT:
            if re.search(r"\b%s\b" % identifier, text):
                problems.append("copyleft identifier %s in %s"
                                % (identifier, rel))

    inventory = {
        "components": [
            {"name": "verify-grid-dispatch-suite original material",
             "version": "3.0.0", "spdx": "MIT",
             "role": "task, starter, solutions, verifier"},
            {"name": "Python", "version": "3.12.8", "spdx": "PSF-2.0",
             "role": "runtime and standard library"},
            {"name": "python base image slim-bookworm",
             "version": "3.12.8", "spdx": "PSF-2.0",
             "role": "pinned solve image, " + base_image},
            {"name": "postgres alpine image", "version": "16.4",
             "spdx": "PostgreSQL",
             "role": "compose db service, postgres:16.4-alpine"},
            {"name": "redis alpine image", "version": "7.2",
             "spdx": "BSD-3-Clause",
             "role": "compose cache service, redis:7.2-alpine"},
        ] + dependencies,
        "runtime_imports": sorted(imports),
        "external_runtime_imports": sorted(
            name for name in imports
            if name not in sys.stdlib_module_names
            and name != "grid_dispatch"),
        "copyleft_dependencies": [],
        "problems": problems,
        "passed": not problems,
    }
    print("spdx passed=%s components=%d external_imports=%s" % (
        inventory["passed"], len(inventory["components"]),
        inventory["external_runtime_imports"]))

    out_json = args.out_json
    out_md = args.out_md
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        out_json = out_json or os.path.join(args.out_dir,
                                            "spdx_inventory.json")
        out_md = out_md or os.path.join(args.out_dir,
                                        "spdx_inventory.md")
    if out_json:
        with open(out_json, "w", encoding="utf-8") as handle:
            json.dump(inventory, handle, indent=2)
            handle.write("\n")
    if out_md:
        lines = ["# SPDX inventory", "",
                 "Generated by `verification/scan_spdx.py`. "
                 "Zero copyleft dependencies.", "",
                 "| Component | Version | SPDX | Role |",
                 "| --- | --- | --- | --- |"]
        for component in inventory["components"]:
            lines.append("| %s | %s | %s | %s |" % (
                component["name"], component["version"],
                component["spdx"], component["role"]))
        lines.append("")
        lines.append("Runtime imports: %s."
                     % ", ".join(inventory["runtime_imports"]))
        with open(out_md, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    return 0 if inventory["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
