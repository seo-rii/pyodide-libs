#!/usr/bin/env python3
"""Prepare a verified Pyodide 314.0.7 fixture and register one Tokenizers wheel."""

import argparse
from email.parser import BytesParser
from hashlib import file_digest
import json
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from urllib.parse import quote
from zipfile import ZipFile


CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
RUNTIME = {
    "pyodide.mjs": "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    "pyodide.asm.mjs": "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    "pyodide.asm.wasm": "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
    "python_stdlib.zip": "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
WHEEL_NAME = re.compile(
    r"tokenizers-([\w.+]+)-(?:cp\d+-abi3|cp314-cp314)-pyemscripten_2026_0_wasm32\.whl"
)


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
            raise RuntimeError(f"SHA256 mismatch for {name}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve()
    fixture = args.fixture.resolve()
    match = WHEEL_NAME.fullmatch(wheel.name)
    if not match:
        parser.error("expected a Tokenizers wheel for pyemscripten_2026_0_wasm32")
    with ZipFile(wheel) as archive:
        (metadata_name,) = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        metadata = BytesParser().parsebytes(archive.read(metadata_name))
    if metadata["Name"] != "tokenizers" or metadata["Version"] != match[1]:
        parser.error("wheel metadata does not match the filename")

    fixture.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, sha256 in RUNTIME.items():
        fetch(fixture, name, sha256)
    lock = json.loads((fixture / "pyodide-lock.json").read_text())

    candidate = fixture / wheel.name
    if wheel != candidate.resolve():
        partial = candidate.with_suffix(".whl.partial")
        try:
            copyfile(wheel, partial)
            partial.replace(candidate)
        finally:
            partial.unlink(missing_ok=True)
    sha256 = digest(candidate)
    lock["packages"]["tokenizers"] = {
        "name": "tokenizers",
        "version": metadata["Version"],
        "file_name": wheel.name,
        "sha256": sha256,
        "imports": ["tokenizers"],
        "depends": [],
        "install_dir": "site",
        "package_type": "package",
    }
    (fixture / "pyodide-test-lock.json").write_text(json.dumps(lock))
    print(json.dumps({"wheel": wheel.name, "sha256": sha256}))


if __name__ == "__main__":
    main()
