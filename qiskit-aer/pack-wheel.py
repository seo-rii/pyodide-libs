#!/usr/bin/env python3
"""Pack the genuine Aer Python package and compiled Emscripten extension."""

from argparse import ArgumentParser
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory


VERSION = "0.18.4+pyodide314.0.7.r1"
TAG = "cp314-cp314-pyemscripten_2026_0_wasm32"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("module", type=Path)
    parser.add_argument("outdir", type=Path)
    args = parser.parse_args()

    module = args.module.read_bytes()
    if not module.startswith(b"\0asm\x01\0\0\0") or b"dylink.0" not in module:
        parser.error("expected an Emscripten Wasm side module")
    args.outdir.mkdir(parents=True, exist_ok=True)
    source = args.source / "qiskit_aer"

    with TemporaryDirectory(dir=args.outdir.parent, prefix="aer-stage-") as work:
        stage = Path(work)
        package = stage / "qiskit_aer"
        for path in source.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".txt", ".csv"}:
                destination = package / path.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path, destination)
        (package / "VERSION.txt").write_text(f"{VERSION}\n")
        (package / "backends" / args.module.name).write_bytes(module)
        info = stage / f"qiskit_aer-{VERSION}.dist-info"
        licenses = info / "licenses"
        licenses.mkdir(parents=True)
        copyfile(args.source / "LICENSE.txt", licenses / "Qiskit-Aer-LICENSE.txt")
        copyfile(args.inputs / "json-3.11.3/LICENSE.MIT", licenses / "nlohmann-json-LICENSE.MIT")
        copyfile(
            args.inputs / "pybind11-3.0.3.dist-info/licenses/LICENSE",
            licenses / "pybind11-LICENSE",
        )
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.4\nName: qiskit-aer\nVersion: {VERSION}\n"
            "Summary: Qiskit Aer CPU simulator for Pyodide\n"
            "Requires-Python: ==3.14.*\n"
            "Requires-Dist: qiskit==2.4.0\nRequires-Dist: numpy>=1.16.3\n"
            "Requires-Dist: scipy>=1.0\nRequires-Dist: python-dateutil>=2.8.0\n"
            "License-File: Qiskit-Aer-LICENSE.txt\n"
            "License-File: nlohmann-json-LICENSE.MIT\n"
            "License-File: pybind11-LICENSE\n"
            "Project-URL: Upstream, https://github.com/Qiskit/qiskit-aer/tree/0.18.4\n\n"
        )
        (info / "WHEEL").write_text(
            f"Wheel-Version: 1.0\nGenerator: pyodide-libs\nRoot-Is-Purelib: false\nTag: {TAG}\n"
        )
        subprocess.run(
            [sys.executable, "-m", "wheel", "pack", "-d", str(args.outdir), str(stage)],
            env={**os.environ, "SOURCE_DATE_EPOCH": "1796688000"},
            check=True,
        )


if __name__ == "__main__":
    main()
