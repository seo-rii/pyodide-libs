# JAX and Pyodide SciPy's Fortran subroutine ABI

Target Pyodide 314.0.7 / CPython 3.14.2 / Emscripten 5.0.3. The pinned JAX
source is `cf107153ae460472d4a8ccb426dffd44c8552f95`. All 60 BLAS/LAPACK
capsules this JAX revision binds are f2c `int`-returning subroutines in
Pyodide's SciPy 1.18.0. The JAX kernel function pointers expect `void`.
A Wasm indirect call checks the result signature, so it traps before
running the legitimate routine even though the return value is unused.

[scipy-f2c-subroutines.patch](build/scipy-f2c-subroutines.patch) applies to that JAX source tree. Under
Emscripten it adapts only SciPy capsule binding. It reads the capsule's
signature, then wraps `int` subroutines through correctly typed C++ calls,
explicitly discards the f2c result, and leaves `void` capsules unchanged.
Other unexpected return types fail registration. This is not a global
prototype change or a replacement implementation of BLAS/LAPACK.

## Diagnostic browser proof

The matching browser driver, worker and adapter are an alternative to the
stock JAX port probes. The use of a diagnostic shim does not certify the
published Forge binary. Generate a fixture with the source repository's
`jax/prepare-fixture.py` and set `PLAYWRIGHT_CORE_PATH` if Playwright is
installed outside this directory. Run:

```
node browser-probe.mjs f2c-forwarded --fixture /path/to/verified/fixture
```

Only for this probe, small Wasm adapters make a well-typed call to each
original SciPy capsule and drop the return. SciPy's own capsule table is
restored immediately after the JAX LAPACK implementation has registered
the pointers. The worker also uses the prior diagnostic `DeviceList`
iterator workaround, without altering the Forge package or its wheel tag.

The exact Pyodide 314.0.7 runtime and original Forge JAX replay passes genuine
JIT, gradients, random, float32 and float64 solve, Cholesky, QR, SVD and
complex Hermitian eigenvalue tests. StableHLO contains the actual native
`lapack_sgetrf_ffi` and `lapack_spotrf_ffi` custom calls. The standalone
probe still does not make native C++ exception handling compatible, nor
produce a Pyodide JAX wheel.

## Native compile check

The complete patched `jaxlib/cpu/lapack.cc` translation unit compiled to a
Wasm object with the official Emscripten 5.0.3 SDK, C++17, `-fwasm-exceptions`,
`-fPIC`, and `-fno-strict-aliasing`. The include paths were the pinned JAX
source, XLA `4a3ed06eee75b376e9aab20211e5ee600790a498` (including its TSL
headers), Abseil `20260526.0`, nanobind
`e2dc00f7a34f935c6cf91948776d59c4709e9fe6`, and the actual Pyodide 314.0.7
CPython and NumPy 2.4.6 headers. `llvm-nm -C` showed the newly emitted typed
adapter symbols. A translation-unit check is not a full JAX/XLA link.
