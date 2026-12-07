# JAX on Pyodide: port investigation

**Experimental diagnostics only. There is no Pyodide JAX wheel here.** The
published Emscripten Forge wasm32 build of JAX
`0.11.2.dev20260824` is built for Emscripten **6.0.8**. These probes use
Pyodide **314.0.7**, CPython **3.14.2**, Emscripten **5.0.3**,
`pyemscripten_2026_0_wasm32`. Matching the Python version is not sufficient.
The Forge binaries and their original Emscripten wheel metadata are unchanged.
They are unpacked in a throwaway, loopback-only Chromium Worker, not installed
as supported Pyodide packages.

## Findings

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
distinguish successful computations from expected runtime failures. No result indicates general JAX compatibility.

## Source-build status

The Emscripten 5.0.3 compiler built JAX's original
`jaxlib/wasm/jax_pyinit_stub.c` with the exact Pyodide headers. The wasm32
object defines `PyInit__jax` and still needs `Wrapped_PyInit__jax` from the
native implementation. A bounded LLVM 23.1.2 CMake probe timed out during
feature detection, before producing an LLVM archive. These are partial steps
only. See [build notes](build/README.md).

## Upstream sources

This directory contains diagnostic source only. The fixture script obtains
the original third-party packages at run time. No third-party wheel, shared
object, or binary is redistributed here.

- [JAX fork and pinned source license](https://github.com/anutosh491/jax/blob/cf107153ae460472d4a8ccb426dffd44c8552f95/LICENSE), Apache-2.0
- [XLA fork and pinned source license](https://github.com/anutosh491/xla/blob/4a3ed06eee75b376e9aab20211e5ee600790a498/LICENSE), Apache-2.0
- [LLVM license](https://github.com/llvm/llvm-project/blob/llvmorg-23.1.2/llvm/LICENSE.TXT), Apache-2.0 WITH LLVM-exception
- [Pyodide license and third-party notices](https://github.com/pyodide/pyodide/blob/314.0.7/LICENSE), MPL-2.0
- [Forge recipe history](https://github.com/emscripten-forge/recipes/pull/7873)
