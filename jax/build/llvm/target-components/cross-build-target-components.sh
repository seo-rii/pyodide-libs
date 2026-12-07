#!/usr/bin/env bash
set -euo pipefail
umask 077
work=$(realpath "${1:?SDK & LLVM workspace}")
export PATH="$work/sdk/install/emscripten:$work/sdk/install/bin:$PATH"
export EM_CONFIG="$work/em-config.template"
export EM_CACHE="$work/target-em-cache"
source="$work/source"
build="$work/build"
jobs=${TARGET_LLVM_JOBS:-3}
shift
if (( $# == 0 )); then set -- LLVMCore LLVMAsmParser MLIRIR MLIRParser; fi
em++ --version | sed -n '1,3p'
for tool in llvm-tblgen mlir-tblgen mlir-pdll; do "$work/host/bin/$tool" --version | sed -n '1,2p'; done
emcmake cmake -G Ninja -S "$source/llvm" -B "$build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS_RELEASE='-O2 -DNDEBUG' -DCMAKE_CXX_FLAGS_RELEASE='-O2 -DNDEBUG' \
  -DCMAKE_INSTALL_PREFIX="$work/target-prefix" \
  -DLLVM_HOST_TRIPLE=wasm32-unknown-emscripten \
  -DLLVM_TARGETS_TO_BUILD='WebAssembly;X86;AArch64' \
  -DLLVM_NATIVE_TOOL_DIR="$work/host/bin" \
  -DLLVM_ENABLE_PROJECTS='mlir;lld' -DBUILD_SHARED_LIBS=OFF \
  -DLLVM_BUILD_TOOLS=OFF -DLLVM_BUILD_UTILS=OFF -DLLVM_INCLUDE_TOOLS=ON \
  -DLLVM_TOOL_LTO_BUILD=OFF -DLLVM_TOOL_LLVM_LTO_BUILD=OFF -DLLVM_TOOL_GOLD_BUILD=OFF -DLLVM_TOOL_REMARKS_SHLIB_BUILD=OFF \
  -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF \
  -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_DOCS=OFF \
  -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_LIBXML2=OFF \
  -DLLVM_ENABLE_THREADS=OFF -DLLVM_ENABLE_PIC=ON -DLLVM_ENABLE_RTTI=OFF \
  -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_ZLIB=OFF \
  -DMLIR_ENABLE_EXECUTION_ENGINE=OFF -DMLIR_ENABLE_BINDINGS_PYTHON=OFF -DMLIR_BUILD_MLIR_C_DYLIB=OFF \
  -DMLIR_TABLEGEN_EXE="$work/host/bin/mlir-tblgen" \
  -DMLIR_PDLL_TABLEGEN_EXE="$work/host/bin/mlir-pdll" \
  -DMLIR_LINALG_ODS_YAML_GEN_EXE="$work/host/bin/mlir-linalg-ods-yaml-gen" \
  -DLLD_BUILD_TOOLS=OFF -DLLD_INCLUDE_TESTS=OFF \
  -DCMAKE_C_FLAGS='-mno-tail-call -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm' \
  -DCMAKE_CXX_FLAGS='-mno-tail-call -msimd128 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -Dwait4=__syscall_wait4'

cmake --build "$build" --parallel "$jobs" --target "$@"
for name in "$@"; do
  archive="$build/lib/lib$name.a"
  test -f "$archive"
  printf '%s %s archive member(s), %s bytes\n' "$name" "$(llvm-ar t "$archive" | wc -l)" "$(stat -c %s "$archive")"
  sha256sum "$archive"
done
