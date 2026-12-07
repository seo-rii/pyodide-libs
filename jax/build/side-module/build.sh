#!/usr/bin/env bash
# Link the original JAX facade against a miniature test provider, not XLA.
set -euo pipefail

jax_source="$(realpath "${1:?usage: build.sh JAX_SOURCE PYODIDE_PYTHON_INCLUDE NEW_OUTPUT}")"
python_include="$(realpath "${2:?provide the Pyodide CPython 3.14.2 target headers}")"
output="${3:?provide a new output directory}"
recipe="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
compiler_version="$(emcc --version)"
if [[ ! $compiler_version =~ [[:space:]]5\.0\.3(-git)?([[:space:]]|$) ]] || \
   ! grep -Eq '^#define PY_VERSION[[:space:]]+"3\.14\.2"$' "$python_include/patchlevel.h"; then
    printf 'Use Emscripten 5.0.3 and the Pyodide CPython 3.14.2 target headers\n' >&2
    exit 1
fi
mkdir "$output"
output="$(realpath "$output")"

flags=(-O2 -m32 -fPIC -fwasm-exceptions -msimd128 -mno-tail-call
       -sSUPPORT_LONGJMP=wasm -I "$python_include")
em++ "${flags[@]}" -sSIDE_MODULE=2 -Wl,-Bsymbolic -Wl,--export=Wrapped_PyInit__jax \
    "$recipe/probe-provider.cc" -o "$output/libjax_probe_provider.so"
emcc "${flags[@]}" -sSIDE_MODULE=2 -Wl,--export=PyInit__jax \
    "$jax_source/jaxlib/wasm/jax_pyinit_stub.c" -o "$output/_jax.so"
emcc "${flags[@]}" -sSIDE_MODULE=2 -Wl,--export=__gxx_wasm_personality_v0 \
    "$recipe/personality-bridge.c" -o "$output/personality-bridge.wasm"
