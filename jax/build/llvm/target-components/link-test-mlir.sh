#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(realpath "${1:?SDK & LLVM workspace}")
here=$(cd -- "$(dirname -- "$0")" && pwd)
build="$work/build"
output="$work/mlir-ir-probe"
mkdir -p "$output"
export PATH="$work/sdk/install/emscripten:$work/sdk/install/bin:$PATH"
export EM_CONFIG="$work/em-config.template"
export EM_CACHE="$work/probe-em-cache"
python3 "$here/ninja-archives.py" "$build" MLIRParser MLIRIR > "$output/archives.txt"
cat "$output/archives.txt"
mapfile -t archives < "$output/archives.txt"
em++ -std=c++17 -O2 -mno-tail-call -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm \
    -I"$work/source/llvm/include" -I"$build/include" -I"$work/source/mlir/include" \
    -I"$build/tools/mlir/include" "$here/mlir_ir_probe.cpp" \
    -Wl,--start-group "${archives[@]}" -Wl,--end-group -o "$output/probe.mjs"
node --input-type=module - "$output/probe.mjs" <<'JS'
import { pathToFileURL } from "node:url";
const { default: run } = await import(pathToFileURL(process.argv[2]));
await run();
JS
file "$output/probe.wasm"
