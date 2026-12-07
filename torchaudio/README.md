# TorchAudio 2.11.1 for Pyodide 314.0.7

This CPU build contains upstream TorchAudio's Python code and two real
WebAssembly side modules for native audio operators. It uses Emscripten
5.0.3 and links against the published Torch side module used by the
[TorchVision recipe](../torchvision/).

Download the verified wheel from the
[GitHub release](https://github.com/seo-rii/pyodide-libs/releases/tag/torchaudio-v2.11.1-pyodide314.0.7.r1).

| Dependency | Exact build |
| --- | --- |
| Pyodide | 314.0.7, CPython 3.14.2, wasm32 ABI `2026_0` |
| Torch | `2.13.0+pyodide314.0.2.r7` |
| TorchAudio | v2.11.1, source commit `455331b1b3bb4aabfe3228f6f911fc3f11ae93b1` |
| Emscripten | 5.0.3, SDK revision `065bfade0ee2c02138b83cb10049d8be95e146b6` |

Upstream TorchAudio 2.11 uses LibTorch's stable ABI and supports Torch
2.11 and newer. The wheel pins the exact Torch Wasm artifact used for
the resulting link and browser tests. Install
[the matching TorchCodec wheel](../torchcodec/) alongside TorchAudio to
enable CPU audio encoding and decoding with `load` and `save`.

- [Upstream TorchAudio 2.11.1](https://github.com/pytorch/audio/releases/tag/v2.11.1)
- [TorchAudio upstream installation and optional dependencies](https://github.com/pytorch/audio/blob/v2.11.1/docs/source/installation.rst)
- [Pinned PyTorch Wasm release](https://github.com/mmtftr/pyodide-pytorch/releases/tag/torch-2.13.0-pyodide-314.0.2-r7)

## Build

Use Linux x86_64, Node.js, Python 3 with `wheel`, Bash, curl, patch, and
standard GNU archive tools. Allow a few GiB of temporary storage for
the SDK and Torch headers. Run from this directory.

```sh
bash build.sh /path/to/empty/work-directory
```

The default build downloads and verifies the exact source archive, SDK,
header wheel and native Torch wheel. To reuse an existing Emscripten 5.0.3
SDK, pass its root as the second argument. The Linux Torch wheel supplies
headers and the published Wasm Torch wheel supplies the `_C.so` link input.
The header patch exposes the Emscripten `size_t` overload used by the Torch
port.

The output is a platform-tagged `torchaudio-2.11.1+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl`.
Its `_torchaudio.wasm` and `libtorchaudio.wasm` are native extensions
with the `.wasm` suffix to defer dynamic loading until Torch has loaded.
TorchAudio temporarily puts the Torch module and library directories on
the loader search path and restores the previous setting afterward.
The wheel includes the upstream TorchAudio and PyTorch license texts. See
[patch and license notices](licenses/README.md).

## Chromium smoke test

Use Node.js 22 or later. Set `PLAYWRIGHT_MODULE` to the absolute path to an
existing Playwright Core `index.mjs` and `CHROMIUM_EXECUTABLE` to an existing
Chromium binary if you already have them.

```sh
npm install --no-save --package-lock=false playwright-core@1.63.0
npx playwright-core install --only-shell chromium
python3 prepare-browser.py /path/to/work-directory/wheel/torchaudio-*.whl /path/to/fixture
node browser-smoke.mjs /path/to/fixture
```

The fixture uses cryptographic hashes for the exact Pyodide runtime and
every downloaded dependency. It adds the locally built TorchAudio wheel
and pinned Torch and filelock wheels into a copy of the runtime lockfile.
The browser test does not go out to the network. It fetches these assets
through an isolated loopback Chromium Worker and loads them from the Python
imports using Pyodide's package loader.

The Chromium 158 worker check passed on this wheel. It exercised native
CPU dispatch and an impulse-response check for `lfilter`, sine-wave
resampling, MelSpectrogram, RNN-T loss and backward gradient, forced
alignment, overdrive, exception propagation from a native operator,
restoration of `LD_LIBRARY_PATH`, and the expected missing-TorchCodec error
from both `load` and `save`.
The same wheel also passed import-triggered installation, native operations,
and a fresh Worker restart through wasm-idle 1.6.0.

[SHA256SUMS](SHA256SUMS) identifies the verified wheel. The build maps local
paths to source-relative paths in the native modules' diagnostics.
