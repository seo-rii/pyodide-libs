#!/usr/bin/env python3
"""Stage the pinned official ONNX wheel and local inference wheel in Pyodide."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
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
ONNX_WHEEL = "onnx-1.23.2-cp312-abi3-pyemscripten_2026_0_wasm32.whl"
ONNX_URL = "https://files.pythonhosted.org/packages/ec/ef/0a69093ffa0b999747b373c75d07182a812722a0e595d21f763a8d406260/" + ONNX_WHEEL
ONNX_DIGEST = "e79e35e152d3095c6910ae81013bbc68679e32bfc0ca76f840968d4b6fdfb864"
WHEEL = "onnxruntime_on_pyodide-1.32.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl"


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def fetch(path, url, sha256):
    if path.is_file() and digest(path) == sha256:
        return
    partial = path.with_suffix(".partial")
    try:
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
                        "--max-time", "120", url, "-o", str(partial)], check=True)
        if digest(partial) != sha256:
            raise RuntimeError(f"SHA-256 mismatch for {path.name}")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def entry(name, version, filename, sha256, imports, depends):
    return dict(name=name, version=version, file_name=filename, sha256=sha256, imports=imports,
                depends=depends, install_dir="site", package_type="package")


def prepare(wheel, fixture):
    if wheel.name != WHEEL:
        raise ValueError(f"Expected {WHEEL}")
    fixture.mkdir(exist_ok=True, parents=True)
    for name, sha256 in RUNTIME.items():
        fetch(fixture / name, CDN + quote(name), sha256)
    lock = json.loads((fixture / "pyodide-lock.json").read_text())
    packages = lock["packages"]

    visited = set()

    def stage_dependency(name):
        if name in visited:
            return
        visited.add(name)
        item = packages[name]
        for dependency in item["depends"]:
            stage_dependency(dependency)
        filename = item["file_name"]
        if Path(filename).name != filename:
            raise ValueError(f"Invalid filename in Pyodide lock: {filename}")
        fetch(fixture / filename, CDN + quote(filename), item["sha256"])

    onnx_dependencies = ["numpy", "protobuf", "typing-extensions", "ml-dtypes"]
    for name in onnx_dependencies:
        stage_dependency(name)
    fetch(fixture / ONNX_WHEEL, ONNX_URL, ONNX_DIGEST)
    packages["onnx"] = entry("onnx", "1.23.2", ONNX_WHEEL, ONNX_DIGEST, ["onnx"], onnx_dependencies)
    candidate = fixture / WHEEL
    sha256 = digest(wheel)
    if wheel != candidate.resolve():
        partial = candidate.with_suffix(".partial")
        try:
            shutil.copyfile(wheel, partial)
            partial.replace(candidate)
        finally:
            partial.unlink(missing_ok=True)
    name = "onnxruntime-on-pyodide"
    packages[name] = entry(name, "1.32.0+pyodide314.0.7.r1", WHEEL, sha256, ["onnxruntime_on_pyodide"], ["numpy"])
    (fixture / "pyodide-test-lock.json").write_text(json.dumps(lock))
    print(f"{sha256}  {WHEEL}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("onnxruntime_wheel", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    prepare(args.onnxruntime_wheel.resolve(), args.fixture.resolve())
