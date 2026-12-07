# Real JAX native CPU side modules for Pyodide

Built pinned, upstream JAX `cpu_feature_guard.c` and `_lapack` (bindings,
LAPACK kernels, tridiagonal solve kernels), plus `_sparse` (bindings and CPU
CSR kernel). Compiler is the official Emscripten 5.0.3 SDK revision
`065bfade0ee2c02138b83cb10049d8be95e146b6` targeting wasm32. The target
headers come from the Pyodide 314.0.7 xbuildenv (CPython 3.14.2) and its
locked NumPy 2.4.6 wheel.

JAX's f2c patch is applied to the pinned LAPACK bindings at build time. No
LAPACK Python or JavaScript adapter is installed. Its native wrappers make
correctly typed calls to the real SciPy `int`-returning Fortran subroutine
capsules, leaving SciPy's own capsule dictionaries alone. The experimental
hybrid tests put the matching 5.0.3 modules into a throwaway copy of the
pinned Forge JAX environment and still use a diagnostic exception bridge for
the *other* Forge 6.0.8 native extensions. They do not create a supported
Pyodide wheel or prove the entire XLA C++ ABI compatible.

## Reproduce

Required toolchain is Linux x86-64, the pinned SDK, CMake/Ninja, Bash,
Python 3, Node and Chromium (Playwright Core). Set the following standalone
paths (the staged input directory must not exist):

```bash
repo=/path/to/pyodide-libs
scratch=$(mktemp -d)
sdk=/path/to/official/emscripten-5.0.3/install
recipe="$repo/jax/build/native-extensions"
python3 "$repo/jax/prepare-fixture.py" --output "$scratch/fixture"
bash "$recipe/prepare-inputs.sh" "$repo" "$scratch/inputs" "$scratch/fixture"
bash "$recipe/build-native.sh" "$scratch/inputs" "$sdk"
modules="$scratch/inputs/native-build/modules"
node "$recipe/native-browser-smoke.mjs" stock --fixture "$scratch/fixture" --modules "$modules" --sparse
```

Use Playwright Core from Node dependencies accessible to the recipe or select
an existing ESM entrypoint with `PLAYWRIGHT_CORE_PATH`. `CHROMIUM_EXECUTABLE`
selects an already installed Chromium.

Optional diagnostic only: generate the repository's Emscripten personality
bridge and run the hybrid and negative control. The control intentionally
expects a signature trap at the first LAPACK solve with the original Forge
binary. The hybrid uses the rebuilt native module in that same environment.

```bash
export EM_CONFIG="$scratch/inputs/native-em-config"
export EM_CACHE="$scratch/inputs/native-em-cache"
export PATH="$sdk/emscripten:$sdk/bin:$PATH"
emcc -O2 -m32 -fPIC -fwasm-exceptions -msimd128 -mno-tail-call \
  -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 -Wl,--export=__gxx_wasm_personality_v0 \
  "$repo/jax/build/side-module/personality-bridge.c" -o "$scratch/personality-bridge.wasm"
node "$recipe/native-browser-smoke.mjs" hybrid --fixture "$scratch/fixture" --modules "$modules" \
  --bridge "$scratch/personality-bridge.wasm" --sparse --async
node "$recipe/native-browser-smoke.mjs" control --fixture "$scratch/fixture" --modules "$modules" \
  --bridge "$scratch/personality-bridge.wasm"
```

## Observed results

- Emscripten/CMake/Ninja linked the real upstream modules. The native LAPACK
  module uses the old stock
  Pyodide `_Unwind_CallPersonality`, not Forge's newer personality symbol.
- Chromium 158 stock Pyodide passed direct native imports, CPU feature guard,
  initialization from real SciPy twice, 61 LAPACK registrations, valid
  numerical handler capsules, and unchanged identity/signatures of all
  1,643 SciPy capsules. No Forge package or exception bridge was loaded in
  this stock case. The real sparse kernel's registration is also valid.
- The synchronous browser hybrid passed real JAX JIT float32/float64 solve,
  Cholesky, QR, SVD, complex eigvalsh, tridiagonal solve, gradients, StableHLO
  export, and direct SciPy after JIT. Compiled StableHLO contains the
  `lapack_sgetrf_ffi` and `lapack_spotrf_ffi` targets, the exact new module
  hashes were verified at Python import paths, and all 1,643 SciPy capsules
  stayed unchanged.
- The negative control passed only by confirming the original, incompatible
  Forge LAPACK module trapped with `function signature mismatch` while
  executing solve, despite the same Forge personality bridge. That negative
  control reports success only when it reproduces the trap.
- The asynchronous browser hybrid additionally JIT-compiled a genuine CSR
  matrix multiply through the new Emscripten 5.0.3 `_sparse.so` kernel. The test
  explicitly registers the native capsule under a distinct FFI target name
  and verifies StableHLO calls it, so execution cannot accidentally use a
  Forge built-in. The result `[[17., 22.], [0., 0.], [17., 20.]]` equals the
  dense NumPy reference (including the all-zero middle row). All LAPACK tests
  and 1,643 unchanged SciPy capsules also passed in this synchronous-to-
  asynchronous repeat.
- The personality bridge is for the isolated experiment only. The matching
  native modules do not require it, as verified in the stock browser test.
  Do not ship the bridge or the module samples as a production wheel.

These component tests cover the rebuilt CPU modules and their use with the
Forge core in the diagnostic hybrid. The complete source-built wheel has its
own installation and compatibility checks.
