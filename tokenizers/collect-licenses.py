#!/usr/bin/env python3
"""Collect license notices from the locked Cargo sources for the Wasm wheel."""

import json
from pathlib import Path
import subprocess
import sys


source = Path(sys.argv[1]).resolve()
manifest = source / "bindings/python/Cargo.toml"
metadata = json.loads(subprocess.check_output([
    "cargo", "metadata", "--locked", "--manifest-path", str(manifest),
    "--filter-platform", "wasm32-unknown-emscripten", "--format-version", "1",
]))
packages = {package["id"]: package for package in metadata["packages"]}
nodes = {node["id"]: node for node in metadata["resolve"]["nodes"]}
root = metadata["resolve"]["root"]
linked = {root}
pending = [root]
while pending:
    for dependency in nodes[pending.pop()]["deps"]:
        package = dependency["pkg"]
        if package not in linked and any(kind["kind"] is None for kind in dependency["dep_kinds"]):
            linked.add(package)
            pending.append(package)

with (source / "THIRD-PARTY-LICENSES").open("w", encoding="utf-8", newline="\n") as output:
    for package in sorted((packages[key] for key in linked - {root}), key=lambda item: item["id"]):
        directory = Path(package["manifest_path"]).parent
        files = {
            path for path in directory.iterdir()
            if path.is_file() and path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
        }
        if package["license_file"]:
            files.add(directory / package["license_file"])
        if package["name"] == "onig_sys":
            files.add(directory / "oniguruma/COPYING")
        if not files:
            raise ValueError(f"No license text found for {package['name']} {package['version']}")

        print(f"\n{package['name']} {package['version']} ({package['license']})", file=output)
        for path in sorted(files):
            print(f"\n--- {path.relative_to(directory)} ---", file=output)
            print(path.read_text(encoding="utf-8"), file=output)
        if package["name"] == "esaxx-rs":
            for name in ("esa.hxx", "sais.hxx"):
                path = directory / "src" / name
                source_text = path.read_text(encoding="utf-8")
                if not source_text.startswith("/*") or "*/" not in source_text:
                    raise ValueError(f"Expected license header in {path.name}")
                print(f"\n--- src/{name} license header ---", file=output)
                print(source_text.split("*/", 1)[0] + "*/", file=output)
