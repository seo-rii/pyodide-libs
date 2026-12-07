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

pin aer.tar.gz https://files.pythonhosted.org/packages/4a/e2/caa8bfeeb1fae850592b5a09c3fc73fc15943f6091d69a1de98c7df8b114/qiskit_aer-0.18.4.tar.gz \
    f3b9e5c6ac3057a845448330c96d5cac9b93ad4048bc44c14d87ae6db31e9839
pin xbuildenv.tar.gz https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.gz \
    682bc46d63b860cbc17af17531718dd741d0b9e68de598874280f06706f7d58d
pin pybind11.whl https://files.pythonhosted.org/packages/ab/87/99f21e9b20899d6dc1bf7544cfe53e5fa17acc21bb267971a540425357d3/pybind11-3.0.3-py3-none-any.whl \
    fb5f8e4a64946b4dcc0451c83a8c384f803bc0a62dd1ba02f199e97dbc9aad4c
pin nlohmann.tar.gz https://codeload.github.com/nlohmann/json/tar.gz/refs/tags/v3.11.3 \
    0d8ef5af7f9794e3263480193c491549b2ba6cc74bb018906202ada498a79406
pin libopenblas.zip https://cdn.jsdelivr.net/pyodide/v314.0.7/full/libopenblas-0.3.31.zip \
    5749b13537da6f03343c34269eb3e922349910883bf90895df0533ab95de9d96

source="$work/qiskit_aer-0.18.4"
tar -xzf aer.tar.gz
tar -xzf nlohmann.tar.gz -C inputs
headers=xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14
tar -xzf xbuildenv.tar.gz -C inputs --strip-components=6 "$headers"
python3 -m zipfile --extract pybind11.whl inputs
python3 -m zipfile --extract libopenblas.zip inputs
patch --batch --fuzz=0 -p1 -d "$source" < "$here/port.patch"

common=(-O1 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm)
"$driver" "${common[@]}" -std=c++17 -fPIC -fvisibility=hidden -DNDEBUG \
    -Wno-unknown-pragmas -ffile-prefix-map="$work"=. -ffile-prefix-map="$sdk"=./emscripten \
    -I "$here/serial-openmp" -I "$source/src" -I "$work/inputs/python3.14" \
    -I "$work/inputs/pybind11/include" -I "$work/inputs/json-3.11.3/include" \
    -c "$source/qiskit_aer/backends/wrappers/bindings.cc" -o "$work/bindings.o"
module="$work/controller_wrappers.cpython-314-wasm32-emscripten.so"
"$driver" "${common[@]}" -sSIDE_MODULE=2 -sEXPORTED_FUNCTIONS=_PyInit_controller_wrappers \
    "$work/bindings.o" "$work/inputs/libopenblas.so" -o "$module"
python3 "$here/pack-wheel.py" "$source" "$work/inputs" "$module" "$work/wheel"
