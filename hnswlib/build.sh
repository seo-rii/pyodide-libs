#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s EMPTY_BUILD_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -- "$2")
mkdir -p -- "$1"
cd -- "$1"
if [[ -n "$(ls -A)" ]]; then
    printf 'Expected an empty build directory.\n' >&2
    exit 2
fi
work=$PWD
mkdir inputs tmp
export EM_CACHE="$work/em-cache"
export TMPDIR="$work/tmp"
if [[ -f "$sdk/emscripten/em++" ]]; then
    driver="$sdk/emscripten/em++"
    export EM_CONFIG="$work/emscripten-config"
    python3 - "$sdk" "$EM_CONFIG" <<'PY'
from pathlib import Path
import shutil
import sys

sdk, config = map(Path, sys.argv[1:])
node = shutil.which("node")
if not node:
    sys.exit("Node.js is required by Emscripten.")
config.write_text(
    f"LLVM_ROOT = {str(sdk / 'bin')!r}\n"
    f"BINARYEN_ROOT = {str(sdk)!r}\n"
    f"NODE_JS = {[node]!r}\n"
)
PY
else
    driver="$sdk/upstream/emscripten/em++"
fi
version=$("$driver" --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3.\n' >&2
    exit 2
fi

pin() {
    local name=$1 url=$2 digest=$3
    curl --retry 3 --fail --silent --show-error --location --max-time 240 "$url" -o "$name"
    printf '%s  %s\n' "$digest" "$name" | sha256sum --check -
}

pin hnswlib.tar.gz https://files.pythonhosted.org/packages/cf/7a/1a9b1405f2eb59515f06c3074750b03e0e96edf7fee0f6dd6df81d9c21d7/hnswlib-0.8.0.tar.gz \
    cb6d037eedebb34a7134e7dc78966441dfd04c9cf5ee93911be911ced951c44c
pin xbuildenv.tar.gz https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.gz \
    682bc46d63b860cbc17af17531718dd741d0b9e68de598874280f06706f7d58d
pin pybind11.whl https://files.pythonhosted.org/packages/ab/87/99f21e9b20899d6dc1bf7544cfe53e5fa17acc21bb267971a540425357d3/pybind11-3.0.3-py3-none-any.whl \
    fb5f8e4a64946b4dcc0451c83a8c384f803bc0a62dd1ba02f199e97dbc9aad4c

source="$work/hnswlib-0.8.0"
tar -xzf hnswlib.tar.gz
headers=xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14
tar -xzf xbuildenv.tar.gz -C inputs --strip-components=6 "$headers"
python3 -m zipfile --extract pybind11.whl inputs
patch --batch --fuzz=0 -p1 -d "$source" < "$here/port.patch"

module=hnswlib.cpython-314-wasm32-emscripten.so
"$driver" -O2 -std=c++17 -fPIC -fvisibility=hidden -DNDEBUG -DNO_MANUAL_VECTORIZATION \
    -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 -sEXPORTED_FUNCTIONS=_PyInit_hnswlib \
    -ffile-prefix-map="$work"=. -ffile-prefix-map="$sdk"=./emscripten \
    -I "$source/hnswlib" -I "$work/inputs/python3.14" -I "$work/inputs/pybind11/include" \
    "$source/python_bindings/bindings.cpp" -o "$module"
python3 "$here/pack-wheel.py" "$source" "$work/inputs" "$module" "$work/wheel"
