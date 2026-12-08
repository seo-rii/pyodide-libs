# hnswlib 0.8.0 on Pyodide 314.0.7

This port builds the upstream hnswlib C++ index and Python bindings for CPython
3.14.2 and `pyemscripten_2026_0_wasm32`. The wheel depends on NumPy. The
single-threaded binding retains the `num_threads` arguments and property for
Python API compatibility. It reports one thread and uses serial loops for both
indexing and searches.

## Build

Use Linux x86_64, Bash, Python 3.11 or newer with `wheel`, Node.js, curl,
patch, GNU archive tools and Emscripten 5.0.3. The recipe pins the source
distribution, Pyodide Python headers and pybind11 3.0.3 by SHA-256.

```sh
bash build.sh /path/to/empty/build-directory /path/to/emscripten-5.0.3-sdk
```

The result is
`hnswlib-0.8.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl`
under the build directory's `wheel/`. Both upstream license texts are bundled.
[SHA256SUMS](SHA256SUMS) records the tested wheel's checksum.

## Browser verification

Set `PLAYWRIGHT_MODULE` to your installed Playwright Core `index.mjs` and
`CHROMIUM_EXECUTABLE` to a Chromium binary, or install them as shown below.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/hnswlib.whl /path/to/fixture
node ../torchaudio/browser-smoke.mjs /path/to/fixture "$PWD/wheel-smoke.py" HNSWLIB_OK hnswlib numpy
```

The smoke compares the native L2 and cosine search results against NumPy, checks
the brute-force API and Python label filters, and verifies index file and pickle
round trips with the same Wasm build. hnswlib's binary index format includes
native-width fields, so use files made by the same wasm32 target and build.
