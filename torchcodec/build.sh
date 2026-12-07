#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s EMPTY_BUILD_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
if [[ $(uname -s)-$(uname -m) != Linux-x86_64 ]]; then
    printf 'This recipe uses the Linux x86_64 SDK and Torch headers.\n' >&2
    exit 2
fi
here="$(cd -- "$(dirname -- "$0")" && pwd)"
sdk="$(realpath -- "$2")"
mkdir -p -- "$1"
cd -- "$1"
if [[ -n "$(ls -A)" ]]; then
    printf 'Expected an empty build directory.\n' >&2
    exit 2
fi
work=$PWD

pin() {
    local name=$1 url=$2 digest=$3
    curl --retry 3 --fail --silent --show-error --location --max-time 240 "$url" -o "$name"
    printf '%s  %s\n' "$digest" "$name" | sha256sum --check -
}

pin torchcodec.tar.gz https://codeload.github.com/meta-pytorch/torchcodec/tar.gz/6902b223f2f08b8af41a7f65b9f7a8b15d634234 \
    183ab14bc783bfbfe285b4db27919174f9f4da4ee31952d4625b388c9ee8bd01
pin ffmpeg-7.1.6.tar.xz https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz \
    d1406dea139dba8b99409d78222272fe25fe30cc5dad7e11c70874f45e4ed17f
tar -xzf torchcodec.tar.gz
tar -xJf ffmpeg-7.1.6.tar.xz

pin torch-host.whl https://download-r2.pytorch.org/whl/cpu/torch-2.13.0%2Bcpu-cp314-cp314-manylinux_2_28_x86_64.whl \
    d20fa53ee744502fa4c69818a720b05ca0d37abd055d4f6e66cae155114bc691
pin torch-wasm.whl https://github.com/mmtftr/pyodide-pytorch/releases/download/torch-2.13.0-pyodide-314.0.2-r7/torch-2.13.0%2Bpyodide314.0.2.r7-cp314-cp314-pyemscripten_2026_0_wasm32.whl \
    074e99919ddc271a0e955c90dac57a0aab5569db5bcf3ae0941b75e11b8a5e69
python3 - <<'PY'
from pathlib import Path
from zipfile import ZipFile

with ZipFile("torch-host.whl") as wheel:
    wheel.extractall("headers", (name for name in wheel.namelist() if name.startswith("torch/include/")))
with ZipFile("torch-wasm.whl") as wheel:
    module = wheel.read("torch/_C.so")
    if not module.startswith(b"\0asm\x01\0\0\0"):
        raise ValueError("Expected the published Wasm PyTorch side module")
    Path("_C.so").write_bytes(module)
PY
rm -- torch-host.whl
patch --batch --fuzz=0 -p1 -d "$work/headers/torch/include" < "$here/../torchaudio/torch-headers.patch"
bash "$here/build-ffmpeg.sh" "$work" "$sdk"
python3 "$here/build-native.py" "$work" "$sdk" "$work/ffmpeg-prefix"
python3 "$here/pack-codec.py" "$work"
