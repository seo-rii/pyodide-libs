#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# -lt 2 || $# -gt 3 ]]; then
    printf 'Usage: %s EMPTY_BUILD_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT [BUILT_FFMPEG_WORK_DIRECTORY]\n' "$0" >&2
    exit 2
fi

here=$(cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -- "$2")
if [[ -x "$sdk/upstream/emscripten/emcc" ]]; then
    sdk="$sdk/upstream"
fi
ffmpeg_override=""
if [[ $# -eq 3 ]]; then
    ffmpeg_override=$(realpath -- "$3")
fi
mkdir -p -- "$1"
cd -- "$1"
if [[ -n "$(ls -A)" ]]; then
    printf 'Expected an empty build directory.\n' >&2
    exit 2
fi
work=$PWD

pin() {
    local name=$1 url=$2 sha256=$3
    curl --retry 3 --fail --silent --show-error --location --max-time 240 "$url" -o "$name"
    printf '%s  %s\n' "$sha256" "$name" | sha256sum --check -
}

pin av-19.0.2.tar.gz \
    https://files.pythonhosted.org/packages/23/01/76b6bf563fe907597cf58f10d10168e93fe588b6db9f2658db87e87efa7e/av-19.0.2.tar.gz \
    bebbc52598886480f4d861c575dc2b020785d6c04e1308680ddcc545e1b94c66
pin xbuildenv-314.0.7.tar.gz \
    https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.gz \
    682bc46d63b860cbc17af17531718dd741d0b9e68de598874280f06706f7d58d
tar -xzf av-19.0.2.tar.gz
tar -xzf xbuildenv-314.0.7.tar.gz
patch --batch --fuzz=0 -p1 -d av-19.0.2 < "$here/port.patch"

ffmpeg=$work
if [[ -n "$ffmpeg_override" ]]; then
    ffmpeg=$ffmpeg_override
else
    bash "$here/build-ffmpeg.sh" "$work" "$sdk"
fi
ffmpeg_archive="$ffmpeg/ffmpeg-8.1.4.tar.xz"
printf '%s  %s\n' 8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac \
    "$ffmpeg_archive" | sha256sum --check -

export PYAV_WASM_FFMPEG_PREFIX="$ffmpeg/ffmpeg-prefix"
test -s "$PYAV_WASM_FFMPEG_PREFIX/include/pyav_ffmpeg_symbols.h"
test -s "$PYAV_WASM_FFMPEG_PREFIX/lib/libpyav_ffmpeg.wasm"
export PATH="$sdk/emscripten:$sdk/bin:$PATH"
export EM_CONFIG="$work/pyav-emscripten-config"
python3.14 - "$sdk" "$EM_CONFIG" <<'PY'
from pathlib import Path
import shutil
import sys

sdk, config = map(Path, sys.argv[1:])
node = shutil.which("node")
if node is None:
    sys.exit("Node.js is required to build the wheel.")
config.write_text(
    f"LLVM_ROOT = {str(sdk / 'bin')!r}\n"
    f"BINARYEN_ROOT = {str(sdk)!r}\n"
    f"NODE_JS = {[node]!r}\n"
)
PY

export EM_CACHE="$work/pyav-em-cache"
export TMPDIR="$work/pyav-tmp"
export PYODIDE_ROOT="$work/xbuildenv/pyodide-root"
export SOURCE_DATE_EPOCH=1796688000
export CFLAGS="-O2 -g0 -ffile-prefix-map=$work=. -ffile-prefix-map=$ffmpeg=./ffmpeg -ffile-prefix-map=$sdk=./emsdk"
mkdir -p "$TMPDIR" "$EM_CACHE" "$work/unbundled"

version=$(emcc --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3, got %s\n' "${version%%$'\n'*}" >&2
    exit 2
fi
cd "$work/av-19.0.2"
pyodide build --no-isolation --skip-emscripten-install --outdir "$work/unbundled"
python3.14 "$here/pack-wheel.py" "$work"/unbundled/*.whl \
    "$PYAV_WASM_FFMPEG_PREFIX/lib/libpyav_ffmpeg.wasm" "$ffmpeg_archive" "$work/wheel"
