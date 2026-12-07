# TorchCodec 1.0.0 for Pyodide 314.0.7

This port cross-builds upstream TorchCodec's CPU extensions and a separate
FFmpeg WebAssembly library. It provides audio file decoding and encoding for
[the matching TorchAudio wheel](../torchaudio/).

Download the wheel and its corresponding FFmpeg source from the
[GitHub release](https://github.com/seo-rii/pyodide-libs/releases/tag/torchcodec-v1.0.0-pyodide314.0.7.r1).
Use [SHA256SUMS](SHA256SUMS) to verify both downloads.

| Dependency | Exact build |
| --- | --- |
| Pyodide | 314.0.7, CPython 3.14.2, Emscripten 5.0.3, `pyemscripten_2026_0_wasm32` |
| PyTorch | `2.13.0+pyodide314.0.2.r7` |
| TorchCodec source | `v1.0.0`, commit `6902b223f2f08b8af41a7f65b9f7a8b15d634234` |
| FFmpeg source | `7.1.6`, LGPL configuration |

The wheel is intended for offline audio processing with CPU tensors. See the
[FFmpeg build flags](build-ffmpeg.sh) for the compiled formats.

## Build

Use Linux x86_64, Node.js, Python 3 with `wheel`, Bash, GNU Make, curl, patch
and the Emscripten 5.0.3 SDK. The build pins the source and Torch artifacts by
SHA-256. Torch's Linux wheel supplies C++ headers and its Pyodide wheel
supplies the native `_C.so` link input.

```sh
bash build.sh /path/to/empty/build-directory /path/to/emscripten-5.0.3-sdk
```

The output is
`torchcodec-1.0.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl`.
The port loads the TorchCodec side module after Torch imports. FFmpeg is
a separate `libtorchcodec_ffmpeg.wasm` dependency that can be rebuilt and
replaced with the same public ABI. Both modules use the Wasm suffix so
Pyodide defers loading until Python imports the package.

## Browser verification

Use a candidate TorchCodec wheel and the verified
[TorchAudio wheel](https://github.com/seo-rii/pyodide-libs/releases/tag/torchaudio-v2.11.1-pyodide314.0.7.r1).
The fixture verifies the core runtime, Torch and each locked dependency and
serves them over loopback. To use an existing browser installation, set
`PLAYWRIGHT_MODULE` to the Playwright Core `index.mjs` and
`CHROMIUM_EXECUTABLE` to the Chromium binary.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/torchcodec.whl /path/to/torchaudio.whl /path/to/fixture
node ../torchaudio/browser-smoke.mjs /path/to/fixture "$PWD/wheel-smoke.py" TORCHCODEC_OK torch torchaudio torchcodec
```

The test checks the native FFmpeg version, audio operator dispatch, PCM WAV
file and file-like I/O, FLAC, metadata and seeking, and TorchAudio's native
file paths. The Python standard library supplies the independent PCM reference.
The same wheel passed these checks and a Worker restart in the published
wasm-idle 1.6.0 Python session API.

## FFmpeg source and notices

The wheel uses [FFmpeg](https://ffmpeg.org/) under the GNU LGPL 2.1 or later.
The release includes the corresponding FFmpeg source archive. See the
[upstream copyright and license notices](licenses/README.md) and the
[build flags](build-ffmpeg.sh) used for the separate FFmpeg side module.
