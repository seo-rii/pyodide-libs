#!/usr/bin/env python3
"""Package the verified ONNX Runtime side module for the pinned Pyodide ABI."""

from argparse import ArgumentParser
from hashlib import file_digest
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory


COMMIT = "fab30a46491a40f5e4c968b80e8a59acbbb91b53"
VERSION = "1.32.0+pyodide314.0.7.r1"
TAG = "cp314-cp314-pyemscripten_2026_0_wasm32"
MODULE_NAME = "onnxruntime_on_pyodide"
RECIPE = Path(__file__).resolve().parent


def pack(work: Path):
    source = work / f"onnxruntime-{COMMIT}"
    wasm = work / "libonnxruntime_pyodide.wasm"
    with wasm.open("rb") as file:
        if file.read(8) != b"\0asm\x01\0\0\0" or b"dylink.0" not in file.read(1024):
            raise ValueError("Expected an Emscripten Wasm side module")

    dist = work / "wheel"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="onnxruntime-wheel-", dir=work) as temporary:
        stage = Path(temporary)
        module = stage / MODULE_NAME
        module.mkdir()
        copyfile(RECIPE / MODULE_NAME / "__init__.py", module / "__init__.py")
        copyfile(wasm, module / wasm.name)

        info = stage / f"{MODULE_NAME}-{VERSION}.dist-info"
        licenses = info / "licenses"
        licenses.mkdir(parents=True)
        copyfile(source / "LICENSE", licenses / "LICENSE")
        copyfile(source / "ThirdPartyNotices.txt", licenses / "ThirdPartyNotices.txt")
        (info / "WHEEL").write_text(
            f"Wheel-Version: 1.0\nGenerator: pyodide-libs\nRoot-Is-Purelib: false\nTag: {TAG}\n"
        )
        (info / "METADATA").write_text("\n".join([
            "Metadata-Version: 2.4",
            "Name: onnxruntime-on-pyodide",
            f"Version: {VERSION}",
            "Summary: ONNX Runtime CPU inference for selected ONNX operators on Pyodide",
            "Requires-Python: >=3.14,<3.15",
            "Requires-Dist: numpy>=2",
            "License-Expression: MIT AND Apache-2.0 AND BSD-3-Clause AND MPL-2.0",
            "License-File: LICENSE",
            "License-File: ThirdPartyNotices.txt",
            f"Project-URL: Upstream ONNX Runtime, https://github.com/microsoft/onnxruntime/tree/{COMMIT}",
            f"Project-URL: Bundled dependency sources, https://github.com/microsoft/onnxruntime/blob/{COMMIT}/cmake/deps.txt",
            "",
            "An independent Python interface for the bundled ONNX Runtime C API.",
            "",
        ]))
        subprocess.run(
            [sys.executable, "-m", "wheel", "pack", "-d", str(dist), str(stage)],
            env={**os.environ, "SOURCE_DATE_EPOCH": "1796500800"},
            check=True,
        )
    wheel = dist / f"{MODULE_NAME}-{VERSION}-{TAG}.whl"
    with wheel.open("rb") as file:
        print(f"{file_digest(file, 'sha256').hexdigest()}  {wheel.name}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    pack(parser.parse_args().work.resolve())
