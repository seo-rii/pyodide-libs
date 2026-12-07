# Hugging Face Tokenizers 0.22.2 for Pyodide 314.0.7

This port builds the upstream Tokenizers Python bindings and Rust/C++ code
for CPython 3.14.2, Emscripten 5.0.3 and `pyemscripten_2026_0_wasm32`. It uses
the upstream 0.22.2 release for compatibility with Transformers 4.57.

The wheel supports synchronous encoding, batch encoding and decoding,
Oniguruma regexes, BPE training and reading or writing `tokenizer.json` in
a single browser worker. Use `Tokenizer.from_file()` with a local
tokenizer. `Tokenizer.from_pretrained()` uses the package's
`huggingface-hub>=0.16.4,<2.0` dependency to resolve a Hub model.
The threaded `async_encode`, `async_encode_batch`,
`async_encode_batch_fast` and `async_decode_batch` methods are unavailable
on this runtime.

## Build

Use a Linux x86_64 host with CPython 3.14, Rust 1.94.1, Emscripten 5.0.3,
Node.js, Bash, GNU gcc/g++, Make, curl and patch. Install
`pyodide-build==0.39.4` and `maturin==1.16.0` into the active Python
environment. The build verifies the Tokenizers source distribution,
the Pyodide cross-build environment and the Rust target libraries by
SHA-256. Cargo resolves crates from the upstream locked versions.

```sh
bash build.sh /path/to/empty/build-directory /path/to/emscripten-5.0.3-sdk
```

The wheel is written under `dist/` in the build directory.
Use [SHA256SUMS](SHA256SUMS) to verify the released artifact.
The wheel includes the upstream license and notices from the locked Rust
dependency sources, including Oniguruma and esaxx.

## Chromium smoke test

The test runs in a fresh Pyodide Worker and serves the pinned runtime
and wheel from loopback. It verifies Unicode WordPiece token IDs and
offsets, batch encoding and decoding, a regex with lookbehind, BPE
training and saving and loading a tokenizer JSON file.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/tokenizers.whl /path/to/fixture
node ../torchaudio/browser-smoke.mjs /path/to/fixture "$PWD/wheel-smoke.py" TOKENIZERS_OK tokenizers
```

Set `PLAYWRIGHT_MODULE` to an existing Playwright Core `index.mjs` and
`CHROMIUM_EXECUTABLE` to an existing Chromium executable to reuse them.
