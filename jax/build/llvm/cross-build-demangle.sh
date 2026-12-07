#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(realpath "${1:?Expected directory containing sdk/install and source/llvm}")
sdk="$work/sdk/install"
export EM_CONFIG="$work/llvm-em-config"
export EM_CACHE="$work/llvm-em-cache"
export PATH="$sdk/emscripten:$sdk/bin:$PATH"
cat > "$EM_CONFIG" <<CONFIG
LLVM_ROOT = '$sdk/bin'
BINARYEN_ROOT = '$sdk'
NODE_JS = '$(command -v node)'
CONFIG
em++ --version | head -3
build="$work/llvm-wasm-build"
emcmake cmake -G Ninja -S "$work/source/llvm" -B "$build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$work/wasm-prefix" \
  -DLLVM_HOST_TRIPLE=wasm32-unknown-emscripten \
  -DLLVM_TARGETS_TO_BUILD='WebAssembly;X86;AArch64' \
  -DLLVM_NATIVE_TOOL_DIR="$work/host/bin" \
  -DLLVM_ENABLE_PROJECTS='' \
  -DLLVM_BUILD_TOOLS=OFF -DLLVM_BUILD_UTILS=OFF -DLLVM_INCLUDE_TOOLS=OFF -DLLVM_TOOL_LTO_BUILD=OFF -DLLVM_TOOL_LLVM_LTO_BUILD=OFF \
  -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF \
  -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_DOCS=OFF \
  -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_LIBXML2=OFF \
  -DLLVM_ENABLE_THREADS=OFF -DLLVM_ENABLE_PIC=ON \
  -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_ZLIB=OFF \
  -DCMAKE_C_FLAGS='-mno-tail-call -msimd128 -fwasm-exceptions' \
  -DCMAKE_CXX_FLAGS='-mno-tail-call -msimd128 -fwasm-exceptions -Dwait4=__syscall_wait4'
sed -n '/LLVM_VERSION_\(MAJOR\|MINOR\|PATCH\)/p;/LLVM_ENABLE_THREADS/p' "$build/include/llvm/Config/llvm-config.h"
cmake --build "$build" --target LLVMDemangle --parallel "${BUILD_JOBS:-2}"
llvm-ar t "$build/lib/libLLVMDemangle.a"
cat > "$work/demangle.cpp" <<'SOURCE'
#include "llvm/Demangle/Demangle.h"
#include <cstdlib>
#include <cstring>
#include <cstdio>
int main() {
  char* demangled = llvm::itaniumDemangle("_Z3fooi");
  if (!demangled || std::strcmp(demangled, "foo(int)") != 0) return 1;
  std::puts(demangled);
  std::free(demangled);
  return 0;
}
SOURCE
em++ -O2 -mno-tail-call -msimd128 -fwasm-exceptions -I"$work/source/llvm/include" -I"$build/include" \
  "$work/demangle.cpp" "$build/lib/libLLVMDemangle.a" -o "$work/demangle.mjs"
node_output=$(node --input-type=module - "$work/demangle.mjs" <<'JS'
import { pathToFileURL } from "node:url";
const { default: run } = await import(pathToFileURL(process.argv[2]));
await run();
JS
)
printf '%s\n' "$node_output"
[[ "$node_output" == "foo(int)" ]]
file "$work/demangle.wasm"
