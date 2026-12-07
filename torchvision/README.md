# TorchVision for Pyodide 314.0.7

This recipe builds the TorchVision 0.28.0 Python package with Emscripten 5.0.3
and the `pyemscripten_2026_0_wasm32` ABI. It links the upstream CPU
operators and image extension to the published `torch-2.13.0+pyodide314.0.2.r7`
side module. The CPU wheel is used only for headers. Its source commit
`cf30153c4c131c8164ee7798e5022d810682e2cb` matches the r7 port and the one
relevant Emscripten public-header patch is included.

Install and activate Emscripten 5.0.3 with emsdk before building, then run:

```sh
bash build.sh /path/to/empty-build-directory /path/to/emsdk
```

The build uses CMake, Ninja, Python 3 with `wheel`, patch and curl. It verifies
SHA-256 for TorchVision source (tag commit
`8fb87713a24951e639c494b0f2a8a81b5f8e33a6`), the Pyodide xbuildenv, both
Torch wheels, and WebP 1.6.0. The pinned SDK verifies its own ports for
libjpeg 9f, libpng 1.6.55 and zlib 1.3.1. GIF decoding uses the unmodified
upstream vendored GIFLIB sources. The output wheel contains the corresponding
license notices.

The wheel is `torchvision-0.28.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl`.
It contains the original TorchVision Python package and real CPU operators.
The Emscripten loading code uses scoped native dependency lookup for the
published Torch package. This build targets CPU tensors and image codecs.
CUDA and native video backends are outside this build.

See `wheel-smoke.py` for regression cases. In a Pyodide 314.0.7 browser with
torch, torchvision and their dependencies in the lockfile, use
`loadPackagesFromImports` on the source, set global `ops_only=False` and run
it.

The previously tested release artifact is 890806 bytes. Its SHA-256 is pinned
in [SHA256SUMS](SHA256SUMS). That checksum identifies the released wheel, not a
guarantee of byte-for-byte equality for a new build on a different host.

## Standalone browser verification

With Node.js 22 or newer, install the Chromium test driver from this directory.
The test requires a local candidate wheel from the build or the corresponding
release. The smoke runner retrieves and checks the SHA-256 of the pinned
Pyodide runtime, Torch and its dependencies, and serves them on loopback.
It runs the original Python regression checks in a cross-origin isolated
Chromium Worker. It does not require access to any deployment or credentials.

```sh
npm install --no-save --package-lock=false playwright-core@1.63.0
npx playwright-core install chromium
node browser-smoke.mjs /path/to/torchvision-0.28.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl
```

To use an existing Chromium installation, set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE` to its executable path. The test exercises
native NMS, ROI align and pool, deformable convolution, CPU ResNet18 inference,
Pillow transforms, PNG/JPEG/GIF/WebP decoding, PNG/JPEG encoding and invalid
image handling. It checks that the native loader restores `LD_LIBRARY_PATH`.

## Attribution

TorchVision and the vendored GIFLIB implementation are from
[PyTorch Vision v0.28.0](https://github.com/pytorch/vision/tree/v0.28.0).
The matching Torch runtime comes from
[mmtftr's Pyodide PyTorch r7 release](https://github.com/mmtftr/pyodide-pytorch/releases/tag/torch-2.13.0-pyodide-314.0.2-r7).
The exact target SDK environment is from
[Pyodide 314.0.7](https://github.com/pyodide/pyodide/releases/tag/314.0.7).
The wheel bundles codec license and attribution texts. The copies in
[licenses/](licenses/) include those notices and the license for the PyTorch
header referenced by the port patch.
