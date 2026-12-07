#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(realpath "${1:?SDK & LLVM workspace}")
here=$(cd -- "$(dirname -- "$0")" && pwd)
build="$work/build"
output="$work/llvm-ir-probe"
mkdir -p "$output"
export PATH="$work/sdk/install/emscripten:$work/sdk/install/bin:$PATH"
export EM_CONFIG="$work/em-config.template"
export EM_CACHE="$work/probe-em-cache"
python3 "$here/ninja-archives.py" "$build" LLVMAsmParser LLVMCore > "$output/archives.txt"
cat "$output/archives.txt"
mapfile -t archives < "$output/archives.txt"
flags=(-std=c++17 -O2 -mno-tail-call -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -I"$work/source/llvm/include" -I"$build/include")
em++ "${flags[@]}" "$here/llvm_ir_probe.cpp" -Wl,--start-group "${archives[@]}" -Wl,--end-group -o "$output/probe.mjs"
node --input-type=module - "$output/probe.mjs" <<'JS'
import { pathToFileURL } from "node:url";
const { default: run } = await import(pathToFileURL(process.argv[2]));
await run();
JS
file "$output/probe.wasm"
if (( $# >= 3 )); then
  headers=$(realpath "$2")
  fixture=$(realpath "$3")
  mkdir -p "$output/fixture"
  grep -Eq '^#define PY_VERSION +"3\.14\.2"' "$headers/patchlevel.h"
  for f in pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm pyodide-lock.json python_stdlib.zip; do
    test -f "$fixture/$f"
    ln -sfn "$fixture/$f" "$output/fixture/$f"
  done
  em++ "${flags[@]}" -I"$headers" -DLLVM_IR_PYTHON_SIDE_MODULE -fPIC \
    -sSIDE_MODULE=2 '-sEXPORTED_FUNCTIONS=_PyInit__llvm_pyprobe' \
    "$here/llvm_ir_probe.cpp" -Wl,--start-group "${archives[@]}" -Wl,--end-group \
    -o "$output/fixture/_llvm_pyprobe.so"
  file "$output/fixture/_llvm_pyprobe.so"
  node "$here/browser-llvm-ir-smoke.mjs" "$output/fixture"
fi
