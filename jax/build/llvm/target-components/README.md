# LLVM and MLIR target archives for Emscripten 5.0.3

This is an incremental native build, not the full static LLVM/MLIR/LLD
prefix required by XLA. It uses the official Emscripten 5.0.3 compiler and
LLVM project 23.1.2, with the SHA-pinned source input listed in the
[build notes](../../README.md).

With `work` pointing to your own scratch directory, extract the official
SDK to `$work/sdk/install` and the pinned LLVM project to `$work/source`.
Keep all of `llvm`, `cmake`, `libc`, `lld`, and `mlir` from the same pin.
Stage exact native TableGen tools with `../prepare-host-tools.sh "$work/host"`.
Configure Emscripten in `$work/em-config.template`, for example:

```sh
cat > "$work/em-config.template" <<EOF
LLVM_ROOT = '$work/sdk/install/bin'
BINARYEN_ROOT = '$work/sdk/install'
NODE_JS = '$(command -v node)'
EOF
bash cross-build-target-components.sh "$work" LLVMCore LLVMAsmParser MLIRIR MLIRParser
bash link-test-support.sh "$work"
bash link-test-ir.sh "$work" /path/to/target/include/python3.14 /path/to/verified/pyodide-fixture
bash link-test-mlir.sh "$work"
```

The CPP inputs use real LLVM/MLIR IR parsing and verification, rather than an
import-only shim. With the Python headers and fixture arguments present, the
LLVM IR script also links a CPython side module and tests it in the stock
Pyodide 314.0.7 Chromium Worker. The browser accepts the same
`PLAYWRIGHT_CORE_PATH` and `CHROMIUM_EXECUTABLE` overrides as the other probes.
The MLIR smoke runs in Node with the newly linked target archives.

LLVM Core/AsmParser, MLIR IR/Parser, and their target dependencies built
successfully. The browser probe parsed valid LLVM IR, handled a malformed
module as a normal Python exception, and parsed another module afterward.
The Node MLIR test parsed, verified, and visited two real operations.
The full JAX build also requires LLD, MLIR bindings and execution-engine
dependencies. This CMake recipe disables the generic MLIR ExecutionEngine's
shared library for its static target subset.
