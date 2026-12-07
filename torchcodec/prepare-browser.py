#!/usr/bin/env python3
"""Stage the pinned Pyodide/Torch fixture plus TorchAudio and TorchCodec."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
import sys


VERSION = "1.0.0+pyodide314.0.7.r1"
TAG = "cp314-cp314-pyemscripten_2026_0_wasm32"
FILENAME = f"torchcodec-{VERSION}-{TAG}.whl"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("torchcodec_wheel", type=Path)
    parser.add_argument("torchaudio_wheel", type=Path)
    parser.add_argument("fixture_dir", type=Path)
    args = parser.parse_args()
    codec = args.torchcodec_wheel.resolve()
    if codec.name != FILENAME:
        parser.error(f"expected {FILENAME}")
    fixture = args.fixture_dir.resolve()
    audio_fixture = Path(__file__).resolve().parents[1] / "torchaudio/prepare-browser.py"
    subprocess.run(
        [sys.executable, str(audio_fixture), str(args.torchaudio_wheel.resolve()), str(fixture)],
        check=True,
    )
    candidate = fixture / FILENAME
    if codec != candidate.resolve():
        partial = candidate.with_suffix(".whl.partial")
        try:
            shutil.copyfile(codec, partial)
            partial.replace(candidate)
        finally:
            partial.unlink(missing_ok=True)
    with candidate.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()
    lockfile = fixture / "pyodide-test-lock.json"
    lock = json.loads(lockfile.read_text())
    lock["packages"]["torchcodec"] = {
        "name": "torchcodec",
        "version": VERSION,
        "file_name": FILENAME,
        "sha256": digest,
        "imports": ["torchcodec"],
        "depends": ["torch"],
        "install_dir": "site",
        "package_type": "package",
    }
    lockfile.write_text(json.dumps(lock))
    print(json.dumps({"wheel": FILENAME, "sha256": digest}))


if __name__ == "__main__":
    main()
