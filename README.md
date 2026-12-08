# Pyodide library ports

Build recipes and browser checks for Python libraries on Pyodide. The current
target is Pyodide 314.0.7 with CPython 3.14.2, Emscripten 5.0.3, and
`pyemscripten_2026_0_wasm32`. Compatibility with other runtimes is not implied.

| Library | Status on this target |
| --- | --- |
| [TorchAudio](torchaudio/) | CPU filtering, resampling, mel spectrograms, RNN-T and forced alignment validated in Chromium. |
| [TorchCodec](torchcodec/) | CPU WAV and FLAC audio I/O, including TorchAudio `load` and `save`, validated in Chromium. |
| [TorchVision](torchvision/) | CPU operators and image codecs validated in Chromium. |
| [Hugging Face Tokenizers](tokenizers/) | Local encoding, decoding, BPE training and tokenizer JSON round trips validated in Chromium. |
| [Qiskit Aer](qiskit-aer/) | CPU circuit simulation, noise models and OpenBLAS-backed matrix-product states validated in Chromium. |
| [ONNX Runtime on Pyodide](onnxruntime/) | Native CPU inference for selected opset 13 models validated in Chromium and wasm-idle 1.6.0. |
| [hnswlib](hnswlib/) | Single-threaded CPU vector search, index persistence and pickle round trips validated in Chromium. |
| [PyAV](pyav/) | Local MP4 encoding, H.264 decoding, RGB frames and coexistence with TorchCodec validated in Chromium. |
| [JAX](jax/) | Source-built JAX 0.11.2.dev20260824 wheels passed CPU JIT, differentiation, LAPACK, and BF16 in Chromium through wasm-idle 1.6.0. |

Each port documents its upstream source, target, build inputs, and verification.
Generated files, upstream archives, SDKs, and private test logs are not stored
in the source tree. Third-party source and binaries retain their upstream
licenses and notices.
