#!/usr/bin/env python3
"""Package the pinned upstream TorchCodec Python code and two Wasm side modules."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory


COMMIT = "6902b223f2f08b8af41a7f65b9f7a8b15d634234"
VERSION = "1.0.0+pyodide314.0.7.r1"
TORCH_VERSION = "2.13.0+pyodide314.0.2.r7"
TAG = "cp314-cp314-pyemscripten_2026_0_wasm32"
RELEASE_SOURCE = (
    "https://github.com/seo-rii/pyodide-libs/releases/download/"
    "torchcodec-v1.0.0-pyodide314.0.7.r1/ffmpeg-7.1.6.tar.xz"
)
RECIPE = Path(__file__).resolve().parent


def copy_module(src, dst):
    data = src.read_bytes()
    if not data.startswith(b"\0asm\x01\0\0\0") or b"dylink.0" not in data:
        raise ValueError(f"{src.name} is not an Emscripten Wasm side module")
    dst.write_bytes(data)


def pack(root):
    source = root / f"torchcodec-{COMMIT}"
    python = source / "src/torchcodec"
    dist = root / "wheel"
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root, prefix="codec-wheel-") as work:
        stage = Path(work)
        package = stage / "torchcodec"
        for path in python.rglob("*"):
            if path.is_file() and (path.suffix == ".py" or path.name == "py.typed"):
                target = package / path.relative_to(python)
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path, target)
        (package / "version.py").write_text(f"__version__ = {VERSION!r}\n")
        subprocess.run(
            ["patch", "--batch", "--fuzz=0", "-p1", "-d", str(stage)],
            input=(RECIPE / "pyodide-loader.patch").read_bytes(),
            check=True,
        )
        copy_module(root / "build/libtorchcodec.wasm", package / "libtorchcodec.wasm")
        copy_module(
            root / "ffmpeg-prefix/lib/libtorchcodec_ffmpeg.wasm",
            package / "libtorchcodec_ffmpeg.wasm",
        )
        info = stage / f"torchcodec-{VERSION}.dist-info"
        licenses = info / "licenses"
        licenses.mkdir(parents=True)
        copyfile(source / "LICENSE", licenses / "TorchCodec-LICENSE")
        copyfile(RECIPE.parent / "torchvision/licenses/PyTorch-LICENSE", licenses / "PyTorch-LICENSE")
        ffmpeg_source = root / "ffmpeg-7.1.6"
        copyfile(ffmpeg_source / "COPYING.LGPLv2.1", licenses / "FFmpeg-COPYING.LGPLv2.1")
        (info / "METADATA").write_text("\n".join([
            "Metadata-Version: 2.4",
            "Name: torchcodec",
            f"Version: {VERSION}",
            "Summary: TorchCodec CPU audio decoding and encoding for Pyodide",
            "Requires-Python: >=3.14,<3.15",
            f"Requires-Dist: torch == {TORCH_VERSION}",
            "License-Expression: BSD-3-Clause AND LGPL-2.1-or-later",
            "License-File: TorchCodec-LICENSE",
            "License-File: PyTorch-LICENSE",
            "License-File: FFmpeg-COPYING.LGPLv2.1",
            f"Project-URL: Upstream, https://github.com/meta-pytorch/torchcodec/tree/{COMMIT}",
            f"Project-URL: FFmpeg source, {RELEASE_SOURCE}",
            "",
            "This CPU wheel uses an independently replaceable LGPL FFmpeg side module.",
            "",
        ]))
        (info / "WHEEL").write_text(
            f"Wheel-Version: 1.0\nGenerator: pyodide-libs\nRoot-Is-Purelib: false\nTag: {TAG}\n"
        )
        subprocess.run(
            [sys.executable, "-m", "wheel", "pack", "-d", str(dist), str(stage)],
            env={**os.environ, "SOURCE_DATE_EPOCH": "1796179200"},
            check=True,
        )
    wheel = dist / f"torchcodec-{VERSION}-{TAG}.whl"
    print(json.dumps({
        "name": wheel.name,
        "bytes": wheel.stat().st_size,
        "sha256": sha256(wheel.read_bytes()).hexdigest(),
    }))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path)
    pack(parser.parse_args().work_dir.resolve())
