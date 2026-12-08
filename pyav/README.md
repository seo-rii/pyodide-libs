# PyAV 19.0.2 for Pyodide 314.0.7

This port builds PyAV's native Cython extensions and FFmpeg 8.1.4 for
CPython 3.14.2, Emscripten 5.0.3 and the `pyemscripten_2026_0_wasm32` ABI.
The wheel supports local file and file-like media input. The build recipe
records the enabled codecs, containers and filters. [FFmpeg configuration](build-ffmpeg.sh)

PyAV links to a separate `libpyav_ffmpeg.wasm` side module. Its FFmpeg symbols
have a dedicated prefix so the same Python Worker can also load the older
FFmpeg build used by TorchCodec.

## Build

Use Linux x86_64 with CPython 3.14.2, Bash, curl, Node.js, GNU Make and
Emscripten 5.0.3. Install the build frontends into a Python environment.

```sh
python3.14 -m pip install pyodide-build==0.39.4 setuptools==84.1.0 cython==3.3.0 wheel==0.48.0
bash build.sh /path/to/empty/build-directory /path/to/emscripten-5.0.3-sdk
```

An optional third argument reuses a completed work directory produced by
`build-ffmpeg.sh`. Set `BUILD_JOBS` to control native build parallelism.
The output directory is `wheel/` under the supplied build directory. It
contains the wheel, corresponding FFmpeg source archive and `SHA256SUMS`.

The PyAV wheel includes upstream's BSD license and the LGPL 2.1 license for
the separate, replaceable FFmpeg library. The recipe builds FFmpeg with the
LGPL configuration and uses the exact corresponding release archive. [FFmpeg source and license information](https://ffmpeg.org/legal.html)

## Verify in Chromium

Use Node.js with Playwright Core and Chromium. If reusing existing
installations, set `PLAYWRIGHT_MODULE` to Playwright Core's `index.mjs` and
`CHROMIUM_EXECUTABLE` to the Chromium binary.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/av.whl /path/to/browser-fixture
node ../torchaudio/browser-smoke.mjs /path/to/browser-fixture "$PWD/wheel-smoke.py" PYAV_OK av
```

The smoke test checks the linked FFmpeg major version, MPEG-4 encoding into
MP4, frame decoding and RGB conversion through NumPy. It reads the result
from both a file path and a Python file-like object.
