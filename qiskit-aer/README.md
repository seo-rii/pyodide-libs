# Qiskit Aer 0.18.4 for Pyodide 314.0.7

This wheel contains Qiskit Aer's CPU simulator and its native WebAssembly
extension. It targets CPython 3.14.2, Emscripten 5.0.3, and the
`pyemscripten_2026_0_wasm32` wheel ABI. It pairs with the Qiskit 2.4.0
Pyodide port and uses Pyodide's OpenBLAS 0.3.31 shared package.

Download the wheel and checksum from the
[GitHub release](https://github.com/seo-rii/pyodide-libs/releases/tag/qiskit-aer-v0.18.4-pyodide314.0.7.r1).

The port runs the default Aer job synchronously within its Python worker and
reports a 512 MiB default simulation memory budget. It builds for CPU execution
with serial OpenMP calls, and uses the f2c return ABI of Pyodide's BLAS and
LAPACK routines. Browser integrations that register the Aer wheel in a Pyodide
package lock should include `libopenblas` in its dependency list so the shared
library is available as the native extension loads.

## Build

Use Bash, Python 3.11 or later with the `wheel` package, Node.js, curl, patch,
the GNU archive tools, and the Linux Emscripten 5.0.3 SDK.

```sh
bash build.sh /path/to/empty/build-directory /path/to/emscripten-5.0.3-sdk
```

The build downloads and verifies the exact Aer source distribution, the
CPython headers from Pyodide's cross-build archive, pybind11, nlohmann JSON and
the OpenBLAS shared package. The wheel is written to the build's `wheel/`
directory and its verified hash is in [SHA256SUMS](SHA256SUMS). Aer,
pybind11 and nlohmann JSON license texts are included.

## Browser verification

Use the published
[Qiskit 2.4.0 Pyodide wheel](https://jungol.co.kr/sandbox-assets/1.6.0/runtime/pyodide-addons/qiskit-2.4.0-cp310-abi3-pyemscripten_2026_0_wasm32.whl).
The fixture checks the SHA-256 of that wheel and the stock runtime and dependencies.
Set `PLAYWRIGHT_MODULE` to a Playwright Core `index.mjs` and
`CHROMIUM_EXECUTABLE` to a Chromium binary if using existing installations.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/qiskit.whl /path/to/qiskit_aer.whl /path/to/fixture
node ../torchaudio/browser-smoke.mjs /path/to/fixture "$PWD/wheel-smoke.py" AER_OK qiskit qiskit_aer
```

The smoke test passed in a Chromium 158 Worker and in Node.js. It runs a
sampled Bell circuit, a density-matrix circuit with depolarizing noise,
and a matrix-product simulation through native LAPACK.
