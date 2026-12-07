#!/usr/bin/env python3
"""Compile real TorchAudio CPU side modules against the published Torch wasm module."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

work = Path(sys.argv[1]).resolve()
sdk = Path(sys.argv[2]).resolve()
jobs = int(os.environ.get("BUILD_JOBS", "3"))
src = work / "audio-455331b1b3bb4aabfe3228f6f911fc3f11ae93b1" / "src"
headers = work / "headers/torch/include"
build = work / "build"
build.mkdir(exist_ok=True)
config = work / "emscripten-config"
if (sdk / "emscripten/em++").is_file():
    driver = sdk / "emscripten/em++"
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required by Emscripten.")
    config.write_text(
        "LLVM_ROOT = " + repr(str(sdk / "bin")) + "\n"
        "BINARYEN_ROOT = " + repr(str(sdk)) + "\n"
        "NODE_JS = " + repr([node]) + "\n"
    )
    env = {**os.environ, "EM_CONFIG": str(config)}
else:
    driver = sdk / "upstream/emscripten/em++"
    env = os.environ.copy()
env["EM_CACHE"] = str(work / "em-cache")
env["TMPDIR"] = str(work)
version = subprocess.check_output([str(driver), "--version"], env=env, text=True).splitlines()[0]
if not re.search(r"\b5\.0\.3(?:-git)?(?:\s|$)", version):
    raise RuntimeError(f"Expected Emscripten 5.0.3, got {version}")
print(version, flush=True)

sources = {
    "_torchaudio": ["_torchaudio.cpp", "utils.cpp"],
    "libtorchaudio": [
        "lfilter.cpp", "overdrive.cpp", "utils.cpp",
        "rnnt/cpu/compute.cpp", "rnnt/compute.cpp",
        "forced_align/cpu/compute.cpp", "forced_align/compute.cpp",
    ],
}
common = ["-O2", "-fwasm-exceptions", "-sSUPPORT_LONGJMP=wasm"]

def run(args):
    print("+", *args, flush=True)
    subprocess.run(args, check=True, env=env)

def compile_one(unit):
    source = src / "libtorchaudio" / unit
    output = build / (unit.replace("/", "_") + ".o")
    run([
        str(driver), "-std=c++20", *common, "-fPIC", "-DNDEBUG",
        f"-ffile-prefix-map={work}=.", f"-ffile-prefix-map={sdk}=./emsdk",
        "-DTORCH_TARGET_VERSION=0x020a000000000000", "-DINCLUDE_ALIGN",
        "-I", str(src), "-I", str(headers), "-I", str(headers / "torch/csrc/api/include"),
        "-c", str(source), "-o", str(output),
    ])
    return unit, output

with ThreadPoolExecutor(max_workers=jobs) as pool:
    objects = dict(pool.map(compile_one, sorted(set(sum(sources.values(), [])))))
for module, units in sources.items():
    run([
        str(driver), *common, "-sSIDE_MODULE=2",
        *(str(objects[unit]) for unit in units),
        str(work / "_C.so"), "-o", str(build / f"{module}.wasm"),
    ])
