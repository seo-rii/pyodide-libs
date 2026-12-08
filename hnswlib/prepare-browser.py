#!/usr/bin/env python3
"""Stage the pinned Pyodide browser runtime and a local hnswlib wheel."""

from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
import subprocess
from urllib.parse import quote


CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
RUNTIME = {
    "pyodide.mjs": "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    "pyodide.asm.mjs": "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    "pyodide.asm.wasm": "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
    "python_stdlib.zip": "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
VERSION = "0.8.0+pyodide314.0.7.r1"
WHEEL = f"hnswlib-{VERSION}-cp314-cp314-pyemscripten_2026_0_wasm32.whl"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def fetch(fixture, name, sha256):
    if name != Path(name).name:
        raise ValueError(f"Invalid asset filename: {name!r}")
    target = fixture / name
    if target.is_file() and digest(target) == sha256:
        return
    partial = target.with_suffix(target.suffix + ".partial")
    try:
        subprocess.run(
            ["curl", "--retry", "2", "--fail", "--silent", "--show-error", "--location",
             "--max-time", "90", CDN + quote(name), "-o", str(partial)],
            check=True,
        )
        if digest(partial) != sha256:
            raise RuntimeError(f"SHA-256 mismatch for {name}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve()
    fixture = args.fixture.resolve()
    if wheel.name != WHEEL:
        parser.error(f"expected {WHEEL}")

    fixture.mkdir(exist_ok=True, parents=True)
    for name, sha256 in RUNTIME.items():
        fetch(fixture, name, sha256)
    lock = json.loads((fixture / "pyodide-lock.json").read_text())
    numpy = lock["packages"]["numpy"]
    fetch(fixture, numpy["file_name"], numpy["sha256"])

    candidate = fixture / WHEEL
    if wheel != candidate.resolve():
        partial = candidate.with_suffix(".whl.partial")
        try:
            copyfile(wheel, partial)
            partial.replace(candidate)
        finally:
            partial.unlink(missing_ok=True)
    sha256 = digest(candidate)
    lock["packages"]["hnswlib"] = {
        "name": "hnswlib",
        "version": VERSION,
        "file_name": WHEEL,
        "sha256": sha256,
        "imports": ["hnswlib"],
        "depends": ["numpy"],
        "install_dir": "site",
        "package_type": "package",
    }
    (fixture / "pyodide-test-lock.json").write_text(json.dumps(lock))
    print(f"{sha256}  {WHEEL}")


if __name__ == "__main__":
    main()
