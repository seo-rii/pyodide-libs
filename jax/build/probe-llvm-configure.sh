#!/usr/bin/env bash
# A deliberately small starting point, not the LLVM/MLIR/LLD build for a JAX wheel.
set -euo pipefail

llvm_source="$(realpath "${1:?usage: probe-llvm-configure.sh LLVM_PROJECT_SOURCE NEW_CMAKE_OUTPUT}")"
llvm_build="${2:?provide a new LLVM build directory}"
mkdir "$llvm_build"
llvm_build="$(realpath "$llvm_build")"

emcmake cmake -G Ninja -S "$llvm_source/llvm" -B "$llvm_build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$llvm_build/install" \
  -DLLVM_HOST_TRIPLE=wasm32-unknown-emscripten \
  -DLLVM_TARGETS_TO_BUILD='WebAssembly;X86;AArch64' \
  -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF \
  -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_DOCS=OFF \
  -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_PROJECTS='' \
  -DLLVM_ENABLE_THREADS=OFF -DLLVM_ENABLE_PIC=ON \
  -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_LIBXML2=OFF \
  -DLLVM_BUILD_TOOLS=OFF -DLLVM_BUILD_UTILS=OFF \
  -DCMAKE_C_FLAGS=-mno-tail-call \
  -DCMAKE_CXX_FLAGS='-mno-tail-call -Dwait4=__syscall_wait4'
cmake --build "$llvm_build" --target LLVMDemangle --parallel "${PROBE_JOBS:-2}"
llvm-ar t "$llvm_build/lib/libLLVMDemangle.a"
