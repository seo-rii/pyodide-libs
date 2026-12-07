#!/usr/bin/env python3
"""Build the upstream TorchCodec CPU operators as a Pyodide side module."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess


TORCHCODEC_COMMIT = "6902b223f2f08b8af41a7f65b9f7a8b15d634234"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("ffmpeg", type=Path)
    parser.add_argument("--stage", choices=("all", "compile", "link"), default="all")
    args = parser.parse_args()
    work, sdk, ffmpeg = (path.resolve() for path in (args.work, args.sdk, args.ffmpeg))
    source = work / f"torchcodec-{TORCHCODEC_COMMIT}" / "src"
    core = source / "torchcodec/_core"
    torch_headers = work / "headers/torch/include"
    ffmpeg_headers = ffmpeg / "include"
    ffmpeg_library = ffmpeg / "lib/libtorchcodec_ffmpeg.wasm"
    build = work / "build"
    build.mkdir(exist_ok=True)

    env = {**os.environ, "EM_CACHE": str(work / "em-cache"), "TMPDIR": str(work)}
    driver = sdk / "emscripten/em++"
    if driver.is_file():
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js is required by Emscripten.")
        config = work / "emscripten-config"
        config.write_text(
            f"LLVM_ROOT = {str(sdk / 'bin')!r}\n"
            f"BINARYEN_ROOT = {str(sdk)!r}\n"
            f"NODE_JS = {[node]!r}\n"
        )
        env["EM_CONFIG"] = str(config)
    else:
        driver = sdk / "upstream/emscripten/em++"
    version = subprocess.check_output([str(driver), "--version"], env=env, text=True).splitlines()[0]
    if not re.search(r"\b5\.0\.3(?:-git)?(?:\s|$)", version):
        raise RuntimeError(f"Expected Emscripten 5.0.3, got {version}")
    print(version, flush=True)

    source_lists = runpy.run_path(str(core / "sources.bzl"))
    units = [
        unit for group in (
            "decoder_core_sources", "ffmpeg_common_sources", "io_sources",
            "file_like_context_sources", "custom_ops_sources", "image_sources",
            "image_ops_sources",
        ) for unit in source_lists[group]
    ]
    common = ["-O2", "-fwasm-exceptions", "-sSUPPORT_LONGJMP=wasm"]

    def run(*args):
        command = [str(driver), *map(str, args)]
        print("+", *command, flush=True)
        subprocess.run(command, env=env, check=True)

    def compile_one(unit):
        run(
            "-std=c++20", *common, "-fPIC", "-fvisibility=hidden", "-DNDEBUG",
            "-DFMT_HEADER_ONLY", "-DTORCH_TARGET_VERSION=0x020b000000000000",
            f"-ffile-prefix-map={work}=.", f"-ffile-prefix-map={sdk}=./emsdk",
            f"-ffile-prefix-map={ffmpeg}=./ffmpeg",
            "-I", source, "-I", torch_headers, "-I", ffmpeg_headers,
            "-c", core / unit, "-o", build / Path(unit).with_suffix(".o"),
        )

    if args.stage != "link":
        with ThreadPoolExecutor(max_workers=int(os.environ.get("BUILD_JOBS", "3"))) as pool:
            list(pool.map(compile_one, units))
    if args.stage != "compile":
        objects = [build / Path(unit).with_suffix(".o") for unit in units]
        run(
            *common, "-sSIDE_MODULE=2", *objects, work / "_C.so", ffmpeg_library,
            "-o", build / "libtorchcodec.wasm",
        )


if __name__ == "__main__":
    main()
