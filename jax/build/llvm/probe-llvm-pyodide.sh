#!/usr/bin/env bash
# Exercise a newly cross-built LLVM archive through a real CPython side module.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
  echo 'Usage: probe-llvm-pyodide.sh LLVM_SOURCE_ROOT LLVM_BUILD_DIR PYODIDE_PYTHON_HEADERS LOCAL_PYODIDE_FIXTURE' >&2
  exit 2
fi
here=$(cd "$(dirname "$0")" && pwd)
source=$(realpath "$1")
build=$(realpath "$2")
py=$(realpath "$3")
fixture=$(realpath "$4")
lib="$build/lib/libLLVMDemangle.a"
test -f "$lib"
test -f "$py/Python.h"
grep -q '#define PY_VERSION *"3.14.2"' "$py/patchlevel.h"
out="$fixture/_llvm_pyprobe.so"
[[ ! -e "$out" ]]
em++ -O2 -mno-tail-call -msimd128 -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm \
  -sSIDE_MODULE=2 '-sEXPORTED_FUNCTIONS=_PyInit__llvm_pyprobe' \
  -I"$py" -I"$source/llvm/include" -I"$build/include" \
  "$here/llvm_pyprobe.cpp" "$lib" -o "$out"
file "$out"
node "$here/browser-llvm-smoke.mjs" "$fixture"
