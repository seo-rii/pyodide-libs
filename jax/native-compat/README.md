# Native forwarding in the published wasm-idle Python session

This is an isolated test, not an installable JAX wheel. The local harness
runs the published `wasm-idle@1.6.0` `createPythonSession` API with stock
Pyodide 314.0.7 and verified, unchanged Forge JAX and jaxlib bytes. It checks
that stock `import jax` fails before experimental inputs are provided, and
that the Worker can restart with no inherited Python or file state.

The first experiment uses explicitly typed Wasm f2c forwarders compiled
with Emscripten 5.0.3. Python registers the pointers through `ctypes`, then
restores all SciPy capsule entries. No Pyodide JavaScript function-table
API or JavaScript numerical implementation is used. A second, preferred
test path replaces Forge's LAPACK side module with the
[rebuilt native `_lapack.so`](../build/native-extensions/README.md).
That native module binds SciPy directly with the proper signatures, so
the test script does not temporarily change any SciPy capsule entries.
Both paths still require the diagnostic exception bridge for Forge `_jax`.

From the checkout root with the verified fixture prepared by
`jax/prepare-fixture.py`, activate the official Emscripten 5.0.3 SDK and
create an independent Node directory:

```sh
scratch=$(mktemp -d)
mkdir "$scratch/app"
npm --prefix "$scratch/app" install --ignore-scripts --save-exact \
  wasm-idle@1.6.0 @wasm-idle/core@1.6.0 vite@8.3.3 playwright-core@1.63.0
npx --prefix "$scratch/app" playwright-core install --only-shell chromium
python3 jax/native-compat/build-forwarders.py "$scratch/native"
emcc -O2 -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 \
  -Wl,--export=__gxx_wasm_personality_v0 jax/build/side-module/personality-bridge.c \
  -o "$scratch/native/personality-bridge.so"
node jax/native-compat/session-probe.mjs "$scratch/app" /path/to/verified/fixture \
  "$scratch/native/jax-f2c.so" "$scratch/native/personality-bridge.so"
```

Append the rebuilt `_lapack.so` path to the last command for the second
lane. The optional `PLAYWRIGHT_CORE_PATH` and `CHROMIUM_EXECUTABLE`
environment variables can select an existing local Playwright and Chromium.
The harness intentionally allows about 64 MiB of workspace data for the
verified Forge transport archive in an isolated test. It does not change
any application quota, production asset routing, or distribution metadata.
The fixture preparation verifies the two upstream Forge archives, and the
session driver verifies the stock Pyodide and wheel hashes again.

Both lanes passed CPU JIT solve, QR and singular values, gradient and
StableHLO checks in Chromium. The real native `IndexError` came back as an
isolated cell error, and the next cell retained the previously compiled
values. JAX worked again after restarting and explicitly provisioning the
new Worker. These representative operations do not imply general support.
