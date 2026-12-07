#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s WORK_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
if [[ $(uname -s)-$(uname -m) != Linux-x86_64 ]]; then
    printf 'This build uses the upstream Linux x86_64 protoc binary.\n' >&2
    exit 2
fi
recipe="$(cd -- "$(dirname -- "$0")" && pwd)"
sdk=$(realpath -- "$2")
mkdir -p -- "$1"
cd -- "$1"
work=$PWD
commit=fab30a46491a40f5e4c968b80e8a59acbbb91b53
source="$work/onnxruntime-$commit"

pin() {
    local name=$1 url=$2 digest=$3
    if [[ ! -f "$name" ]]; then
        curl --retry 3 --fail --silent --show-error --location --max-time 360 "$url" -o "$name.partial"
        mv -- "$name.partial" "$name"
    fi
    printf '%s  %s\n' "$digest" "$name" | sha256sum --check -
}

if [[ ! -d "$source" ]]; then
    pin onnxruntime.tar.gz "https://codeload.github.com/microsoft/onnxruntime/tar.gz/$commit" \
        b5e568e990dd07f9f8a48277baeded007db338156d0f2c6fc1e75de4340b0a68
    tar -xzf onnxruntime.tar.gz --exclude='*/onnxruntime/test/testdata' --exclude='*/js/test/testdata' --exclude='*/docs/images'
fi
# Keep the embedded JavaScript body valid in Emscripten's dynamic loader.
if ! patch --dry-run --force --reverse --fuzz=0 -p1 -d "$source" < "$recipe/emscripten-asm.patch" > /dev/null 2>&1; then
    patch --batch --forward --fuzz=0 -p1 -d "$source" < "$recipe/emscripten-asm.patch"
fi
flatbuffers=flatbuffers-23.5.26-py2.py3-none-any.whl
pin "$flatbuffers" "https://files.pythonhosted.org/packages/6f/12/d5c79ee252793ffe845d58a913197bfa02ae9a0b5c9bc3dc4b58d477b9e7/$flatbuffers" \
    c0ff356da363087b915fde4b8b45bdda73432fc17cddb3c8157472eab1422ad1
python3 -m zipfile -e "$flatbuffers" "$work/host-tools"

export EM_CACHE="$work/em-cache"
export TMPDIR="$work"
if [[ -f "$sdk/emscripten/emcc" ]]; then
    emscripten="$sdk/emscripten"
    export EM_CONFIG="$work/emscripten-config"
    python3 - "$sdk" "$EM_CONFIG" <<'PY'
from pathlib import Path
import shutil
import sys

sdk, config = map(Path, sys.argv[1:])
node = shutil.which("node")
if not node:
    sys.exit("Node.js is required by Emscripten")
config.write_text(
    f"LLVM_ROOT = {str(sdk / 'bin')!r}\n"
    f"BINARYEN_ROOT = {str(sdk)!r}\n"
    f"NODE_JS = {[node]!r}\n"
)
PY
else
    emscripten="$sdk/upstream/emscripten"
fi
version=$("$emscripten/emcc" --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3, got %s\n' "${version%%$'\n'*}" >&2
    exit 2
fi

PYTHONPATH="$work/host-tools" python3 "$source/tools/ci_build/reduce_op_kernels.py" "$recipe/operators.config" \
    --cmake_build_dir "$work/build" --is_extended_minimal_build_or_higher
flags="-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -ffile-prefix-map=$work=. -ffile-prefix-map=$sdk=./emsdk"
# Keep diagnostics for older dependency headers without promoting them to errors.
cmake --compile-no-warning-as-error -S "$source/cmake" -B "$work/build" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$emscripten/cmake/Modules/Platform/Emscripten.cmake" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=ON \
    "-DCMAKE_C_FLAGS=$flags" "-DCMAKE_CXX_FLAGS=$flags" \
    '-DCMAKE_C_FLAGS_RELEASE=-O1 -DNDEBUG' '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' \
    -Donnxruntime_BUILD_WEBASSEMBLY_STATIC_LIB=ON -Donnxruntime_BUILD_UNIT_TESTS=OFF \
    -Donnxruntime_BUILD_OPSCHEMA_LIB=OFF -Donnxruntime_DISABLE_CONTRIB_OPS=ON \
    -Donnxruntime_DISABLE_ML_OPS=ON -Donnxruntime_DISABLE_EXTERNAL_INITIALIZERS=ON \
    -Donnxruntime_REDUCED_OPS_BUILD=ON -Donnxruntime_ENABLE_WEBASSEMBLY_SIMD=ON \
    -Donnxruntime_USE_FULL_PROTOBUF=OFF -DFETCHCONTENT_QUIET=ON
# The upstream bundle rule does not track changes to its constituent archives.
if [[ -f "$work/build/libonnxruntime_webassembly.a" ]]; then
    rm -- "$work/build/libonnxruntime_webassembly.a"
fi
cmake --build "$work/build" --target bundling_target --parallel "${BUILD_JOBS:-2}"

"$emscripten/emcc" -std=c11 -O1 -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm \
    -I "$source/include/onnxruntime/core/session" -c "$recipe/bridge.c" -o "$work/bridge.o"
"$emscripten/em++" -O1 -flto -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 \
    "$work/bridge.o" "$work/build/libonnxruntime_webassembly.a" -o "$work/libonnxruntime_pyodide.wasm"
python3 "$recipe/pack-wheel.py" "$work"
