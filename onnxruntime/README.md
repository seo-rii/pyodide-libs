# ONNX Runtime 1.32.0 on Pyodide 314.0.7

[Download the verified Pyodide wheel](https://github.com/seo-rii/pyodide-libs/releases/tag/onnxruntime-on-pyodide-v1.32.0-pyodide314.0.7.r1).

The `onnxruntime-on-pyodide` wheel uses Microsoft's ONNX Runtime CPU provider
through its C API. It targets CPython 3.14.2, Emscripten 5.0.3 and the
`pyemscripten_2026_0_wasm32` ABI. The independent Python interface is
`onnxruntime_on_pyodide.Session`.

```python
import numpy as np
from onnxruntime_on_pyodide import Session

with Session('model.onnx') as session:
    predictions = session.run({'features': np.array([[1, 2]], dtype=np.float32)})
```

`Session` accepts a file path or serialized model bytes. `run` accepts a
mapping from names to dense NumPy tensors and returns a mapping of copied
output tensors. The `output_names` keyword selects and orders outputs.

The wheel targets single-threaded inference with self-contained ONNX models
and the opset 13 operators in [operators.config](operators.config). Test
models should use the operator set and tensor types supported by their
specific operators. The Python interface covers dense numeric and Boolean
tensors, so sequences, maps and string tensors require other bindings.

## Build

Use Linux x86_64, Node.js, Python 3 with `wheel`, Bash, curl, patch, CMake 3.28 or
newer, Ninja and the Emscripten 5.0.3 SDK. The recipe verifies the source
archive and host build helper. Upstream ORT CMake checks the hashes of its
third-party dependencies. Pass a dedicated work directory to keep the build
and caches together.

```sh
bash build.sh /path/to/work-directory /path/to/emscripten-5.0.3-sdk
```

The [loader patch](emscripten-asm.patch) preserves the JavaScript body of
ORT's synchronous external-data hook when Emscripten loads it dynamically.

The result is
`onnxruntime_on_pyodide-1.32.0+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl`.
The verified binary is recorded in [SHA256SUMS](SHA256SUMS).
The wheel links the ORT static library and [the C API bridge](bridge.c) into
one side module. The upstream MIT license and third-party notices ship in
the wheel. The [bundled dependency manifest](https://github.com/microsoft/onnxruntime/blob/fab30a46491a40f5e4c968b80e8a59acbbb91b53/cmake/deps.txt)
lists the source and checksum for each dependency, including Eigen's
MPL-licensed components. [Upstream WebAssembly build documentation](https://onnxruntime.ai/docs/build/web.html)

## Chromium validation

Use `PLAYWRIGHT_MODULE` and `CHROMIUM_EXECUTABLE` to reuse an existing
Playwright Core installation and Chromium binary. For a fresh installation,
run the following commands from this directory.

```sh
(cd ../torchaudio && npm install --no-save --package-lock=false playwright-core@1.63.0 && npx playwright-core install --only-shell chromium)
python3 prepare-browser.py /path/to/onnxruntime.whl /path/to/fixture
node ../torchaudio/browser-smoke.mjs /path/to/fixture "$PWD/wheel-smoke.py" ONNXRUNTIME_CPU_OK onnx onnxruntime_on_pyodide
```

The local fixture verifies the browser runtime, dependencies and ONNX wheel
by SHA-256. The smoke creates and validates an ONNX model, then checks native
MatMul, Add and Relu against NumPy, dynamic batch sizes, named outputs,
file/byte loading and status propagation from ONNX Runtime.
The verified wheel passed in Chromium 158 and in a wasm-idle 1.6.0 Python
session, including import-triggered installation after a Worker restart.
