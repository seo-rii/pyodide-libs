#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
if [[ $# -lt 1 || $# -gt 2 ]]; then
    printf 'Usage: %s EMPTY_BUILD_DIRECTORY [EMSCRIPTEN_5_0_3_SDK_ROOT]\n' "$0" >&2
    exit 2
fi
if [[ $(uname -s)-$(uname -m) != Linux-x86_64 ]]; then
    printf 'This recipe uses the Linux x86_64 Emscripten SDK and Torch header wheel.\n' >&2
    exit 2
fi
sdk_root=
if [[ $# == 2 ]]; then
    sdk_root=$(realpath -- "$2")
    if [[ ! -f "$sdk_root/emscripten/em++" && ! -f "$sdk_root/upstream/emscripten/em++" ]]; then
        printf 'Expected the root of an existing Emscripten SDK.\n' >&2
        exit 2
    fi
fi
mkdir -p "$1"
cd "$1"
if [[ -n "$(ls -A)" ]]; then
    printf 'Expected an empty build directory.\n' >&2
    exit 2
fi
work=$PWD
pin() {
    local name=$1 url=$2 digest=$3
    curl --retry 3 --fail --silent --show-error --location "$url" -o "$name"
    printf '%s  %s\n' "$digest" "$name" | sha256sum -c -
}
if [[ -z "$sdk_root" ]]; then
    pin sdk.tar.xz https://storage.googleapis.com/webassembly/emscripten-releases-builds/linux/065bfade0ee2c02138b83cb10049d8be95e146b6/wasm-binaries.tar.xz \
        7ae996db24911edc535cccf069fb8a3ed63e8dac7abe58e758431abfe3255165
    mkdir sdk
    tar -xJf sdk.tar.xz -C sdk
    rm sdk.tar.xz
    sdk_root="$work/sdk/install"
fi
pin audio.tar.gz https://codeload.github.com/pytorch/audio/tar.gz/455331b1b3bb4aabfe3228f6f911fc3f11ae93b1 \
    f51eed065e6e62645e5b9066e7c79832ccc9f4a8ae6a16144411558b7f17ade0
tar -xzf audio.tar.gz
pin torch-host.whl https://download-r2.pytorch.org/whl/cpu/torch-2.13.0%2Bcpu-cp314-cp314-manylinux_2_28_x86_64.whl \
    d20fa53ee744502fa4c69818a720b05ca0d37abd055d4f6e66cae155114bc691
pin torch.whl https://github.com/mmtftr/pyodide-pytorch/releases/download/torch-2.13.0-pyodide-314.0.2-r7/torch-2.13.0%2Bpyodide314.0.2.r7-cp314-cp314-pyemscripten_2026_0_wasm32.whl \
    074e99919ddc271a0e955c90dac57a0aab5569db5bcf3ae0941b75e11b8a5e69
python3 - <<'PY'
from pathlib import Path
from zipfile import ZipFile
with ZipFile("torch-host.whl") as wheel:
    wheel.extractall("headers", (name for name in wheel.namelist() if name.startswith("torch/include/")))
with ZipFile("torch.whl") as wheel:
    Path("_C.so").write_bytes(wheel.read("torch/_C.so"))
PY
rm torch-host.whl
patch --batch --fuzz=0 -p1 -d "$work/headers/torch/include" < "$here/torch-headers.patch"
python3 "$here/build-native.py" "$work" "$sdk_root"
python3 "$here/pack-audio.py" "$work"
