# JAX on Pyodide

JAX and `jaxlib` `0.11.2.dev20260824` built from the pinned sources pass
normal wheel installation and CPU execution in Chromium through wasm-idle
1.6.0 on Pyodide 314.0.7. The port targets CPython 3.14.2, Emscripten
5.0.3, and `pyemscripten_2026_0_wasm32`. See the
[build notes](build/README.md) and [wheel checks](release-check/README.md).

## Original Forge diagnostics

The published Emscripten Forge wasm32 binary of the same JAX version uses
Emscripten 6.0.8. The experiments below unpack that binary and its original
wheel metadata in an isolated Chromium Worker running Pyodide 314.0.7.

| Probe on Pyodide 314.0.7 | Result |
| --- | --- |
| Import JAX and transfer an `int32` array to and from CPU | Pass |
| Native `DeviceList` constructor, indexed access, and first iterator step | Pass |
| Exhaust native iteration or pass an out-of-range index | Fatal Wasm `unreachable` through C++ `std::terminate`, instead of a normal Python exception |
| Evaluate `jnp.arange(5).sum()` with the original build | Fatal Wasm `unreachable`. The asynchronous worker can leave the promise pending. The original sum also fails on Pyodide 314.0.8. |
| Replace just `DeviceList.__iter__` with indexed native access for diagnosis | Genuine array sum, differentiated JIT, `int32` JIT, and seeded random pass |
| Evaluate `jax.jit(jnp.linalg.solve)` with that diagnostic change | Fatal Wasm `function signature mismatch` |
| Inspect Pyodide SciPy BLAS/LAPACK capsules | `sgetrf`, `sgetrs`, `sgesv`, and `sgemm` use an `int` return. The Forge JAX LU kernel declares a `void` target. |

An indexed iterator is not a fix for the other native exception paths or the
BLAS/LAPACK signature. The published Forge build passes JIT, gradient, random,
LAPACK, and StableHLO tests on its matching Forge runtime.
[Forge CI](https://github.com/emscripten-forge/recipes/actions/runs/40442039358/job/121984484954)
[Pyodide compatibility discussion](https://github.com/pyodide/pyodide-recipes/issues/187#issuecomment-7123851148)

## Follow-up compatibility tests

Emscripten 6.0.8 added the `__gxx_wasm_personality_v0` entry point used by
Forge JAX. The Pyodide 314.0.7 host instead exports the earlier
`_Unwind_CallPersonality`. The tested Wasm exception tag is not mismatched.
The missing function is called during nanobind's landing pad and the
outer catch-all then terminates the worker.
[5.0.3 libunwind](https://github.com/emscripten-core/emscripten/blob/5.0.3/system/lib/libunwind/src/Unwind-wasm.c)
[6.0.8 libc++abi](https://github.com/emscripten-core/emscripten/blob/6.0.8/system/lib/libcxxabi/src/cxa_personality.cpp)

A small test-only side module forwards the newer entry point to the
existing Pyodide function. With [the f2c capsule adapters](f2c.md), the
original Forge binary then passes ordinary `DeviceList` exhaustion and
`IndexError` without replacing its iterator, followed by JIT, gradients,
seeded random, LAPACK, and StableHLO export. The worker uses verified,
unchanged Forge binaries and the stock Pyodide bootstrap. The two adapters
isolate the incompatibilities, but testing this path does not certify the
Forge wheel for Pyodide or replace a 5.0.3 rebuild. Both synchronous and
asynchronous Chromium runs passed the test.

Use the inputs in [the build notes](build/README.md) to build the diagnostic
bridge. From `jax/`, with the fixture prepared and the browser installed:

```sh
bash build/side-module/build.sh /path/to/jax /path/to/target/include/python3.14 /tmp/jax-side-module
node browser-probe.mjs compatibility --personality-bridge /tmp/jax-side-module/personality-bridge.wasm
node browser-probe.mjs compatibility --async --personality-bridge /tmp/jax-side-module/personality-bridge.wasm
```

## Native module and application session checks

JAX's `_lapack`, `_sparse`, and `cpu_feature_guard` were rebuilt with the
Emscripten 5.0.3 ABI and loaded on stock Pyodide through
[the native extension recipe](build/native-extensions/README.md).
JIT tests using the rebuilt LAPACK and sparse kernels against the Forge
core passed on CPU, without a JavaScript f2c layer. The latter combination
remains a diagnostic hybrid and still needs the exception bridge for the
Forge core.

The [published wasm-idle 1.6.0 PythonSession probe](native-compat/README.md)
also passed independent cells, native `IndexError` recovery, and reset into
a new Worker with the rebuilt LAPACK module. This was a local test with
explicitly provided inputs, not an addon installation in Trinity.

### BF16 scalar broadcast in the original Forge binary

The current Forge core aborts in LLVM instruction selection for BF16 scalar
broadcast in the stock Pyodide worker, including direct
`jnp.ones((4, 3), dtype=jnp.bfloat16)` and JIT broadcast of a BF16 input.
Wasm frames resolve to `llvm::SelectionDAGISel::CannotYetSelect` and
`llvm::report_fatal_error`. Float32 FFT and convolution, BF16 arange and
reshape, compiled float32-to-BF16 conversion, and host-fed BF16 matmul
pass as independent tests. Broadcast of float32 ones followed by a
separately compiled BF16 conversion passes. This narrower success is not
a replacement for fixing BF16 broadcast in the backend.

Disabling XLA backend optimization and rewriting the operation as a fused
uint16 bitcast/broadcast/bitcast did not stop the trap. Emitting the final
CPU IR separately showed that wasm32 LLVM instruction selection could not
lower a BF16 load used directly by BF16 stores. The
[XLA patch](build/xla-wasm-bf16-storage-copy.patch) lowers only those scalar,
storage-only operations to 16-bit integer loads and stores before code
generation. Exact Wasm kernels built from the captured IR passed for
4×3, 256×256, 49×67, and 1009-element outputs, including signed zero and
NaN payloads. These kernel tests do not qualify a complete `jaxlib` wheel.

```sh
node browser-probe.mjs compatibility-bf16-broadcast --personality-bridge /tmp/jax-side-module/personality-bridge.wasm
```

This negative probe first checks a positive float32-to-BF16 conversion
and then expects the fatal broadcast trap. Do not treat exit 0 as support
for the failing operation. The cause has not been checked on the original
Forge 6.0.8 host, so it is not attributed solely to the Emscripten ABI.

## Reproduce in Chromium

Use Python 3.10+, `curl`, Node.js 22+, and Chromium with the dependencies
required by Playwright. Run these from this directory.

```sh
python3 prepare-fixture.py
npm ci
npx playwright-core install --only-shell chromium

node browser-probe.mjs iterate
node browser-probe.mjs index-error
node browser-probe.mjs dispatch
node browser-probe.mjs dispatch --async
node browser-probe.mjs patched
node browser-probe.mjs capsules
```

The fixture preparer checks SHA-256 for both original Forge packages, for
Pyodide runtime files, and for all dependency wheels. The Pyodide release CDN
files match the decompressed runtime at wasm-idle commit
`80f1700a1c250c3408726d1dff801f68ad214517`. An existing local checkout with
that commit can also provide these inputs via `prepare-fixture.py --wasm-idle PATH`.

The driver can use an existing Playwright or Chromium installation through
`PLAYWRIGHT_CORE_PATH` (the ESM entry point) and `CHROMIUM_EXECUTABLE`. Use
`prepare-fixture.py --output PATH` and `browser-probe.mjs --fixture PATH`
to keep the approximately 80 MiB of fixture files outside the default
`.fixture/` directory. In asynchronous mode the driver detects the pending
promise with a bounded `--timeout` in milliseconds. An exit code of 0 means
the expected diagnostic outcome was seen, including a fatal trap or pending promise for the
negative cases. A timeout at the expected stage without a captured error is
reported as a pending promise, not as an observed trap. The JSON records
distinguish successful computations from expected runtime failures.

## Source-build status

The native wheel contains 19 side modules with 27 verified initialization
exports. A separate Node probe executed LLVM code generation and LLD
inside WebAssembly and ran the resulting module. The full Chromium session
passed JIT differentiation, LAPACK, seeded random sampling, sparse matrix
multiplication, BF16 scalar broadcasting with exact bit patterns, native
exception handling, StableHLO export, and a cold Worker restart.

## Upstream sources

The fixture script downloads the diagnostic inputs and verifies their
hashes. The repository contains the source patches and tests.
The [third-party patch notices](licenses/README.md) include the applicable
upstream license texts and identify the changes for each project.

- [JAX fork and pinned source license](https://github.com/anutosh491/jax/blob/cf107153ae460472d4a8ccb426dffd44c8552f95/LICENSE), Apache-2.0
- [XLA fork and pinned source license](https://github.com/anutosh491/xla/blob/4a3ed06eee75b376e9aab20211e5ee600790a498/LICENSE), Apache-2.0
- [LLVM license](https://github.com/llvm/llvm-project/blob/llvmorg-23.1.2/llvm/LICENSE.TXT), Apache-2.0 WITH LLVM-exception
- [Pyodide license and third-party notices](https://github.com/pyodide/pyodide/blob/314.0.7/LICENSE), MPL-2.0
- [Forge recipe history](https://github.com/emscripten-forge/recipes/pull/7873)
