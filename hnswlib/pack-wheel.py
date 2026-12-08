#!/usr/bin/env python3
"""Pack the hnswlib Pyodide extension and the upstream license texts."""

from argparse import ArgumentParser
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory


VERSION = "0.8.0+pyodide314.0.7.r1"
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

    with TemporaryDirectory(dir=args.outdir.parent, prefix="hnswlib-wheel-") as directory:
        stage = Path(directory)
        (stage / args.module.name).write_bytes(module)
        info = stage / f"hnswlib-{VERSION}.dist-info"
        licenses = info / "licenses"
        licenses.mkdir(parents=True)
        copyfile(args.source / "LICENSE", licenses / "hnswlib-LICENSE")
        copyfile(
            args.inputs / "pybind11-3.0.3.dist-info/licenses/LICENSE",
            licenses / "pybind11-LICENSE",
        )
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.4\nName: hnswlib\nVersion: {VERSION}\n"
            "Summary: HNSW approximate nearest-neighbor search for Pyodide\n"
            "Requires-Python: ==3.14.*\nRequires-Dist: numpy\n"
            "License-File: hnswlib-LICENSE\nLicense-File: pybind11-LICENSE\n"
            "Project-URL: Upstream, https://github.com/nmslib/hnswlib/tree/v0.8.0\n\n"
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
