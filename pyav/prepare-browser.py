"""Stage the PyAV wheel and pinned runtime for a loopback Chromium test."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import runpy
import shutil
from urllib.parse import quote

VERSION = "19.0.2+pyodide314.0.7.r1"
WHEEL = f"av-{VERSION}-cp314-cp314-pyemscripten_2026_0_wasm32.whl"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    wheel, fixture = args.wheel.resolve(), args.fixture.resolve()
    if wheel.name != WHEEL:
        parser.error(f"Expected {WHEEL}")

    fixture.mkdir(parents=True, exist_ok=True)
    common = runpy.run_path(Path(__file__).resolve().parents[1] / "onnxruntime/prepare-browser.py")
    fetch, cdn = common["fetch"], common["CDN"]
    for name, sha256 in common["RUNTIME"].items():
        fetch(fixture / name, cdn + quote(name), sha256)
    lock = json.loads((fixture / "pyodide-lock.json").read_text())
    numpy = lock["packages"]["numpy"]
    filename = numpy["file_name"]
    if Path(filename).name != filename:
        raise ValueError("Invalid NumPy filename in the Pyodide lock")
    fetch(fixture / filename, cdn + quote(filename), numpy["sha256"])

    dest = fixture / WHEEL
    if wheel != dest.resolve():
        partial = dest.with_suffix(".partial")
        try:
            shutil.copyfile(wheel, partial)
            partial.replace(dest)
        finally:
            partial.unlink(missing_ok=True)
    with dest.open("rb") as file:
        sha256 = file_digest(file, "sha256").hexdigest()
    lock["packages"]["av"] = common["entry"]("av", VERSION, WHEEL, sha256, ["av"], ["numpy"])
    (fixture / "pyodide-test-lock.json").write_text(json.dumps(lock))
    print(f"{sha256}  {WHEEL}")


if __name__ == "__main__":
    main()
