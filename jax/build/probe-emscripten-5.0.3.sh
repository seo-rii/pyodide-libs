#!/usr/bin/env bash
# Compile the upstream facade as an object only. It cannot be imported as jaxlib.
set -euo pipefail

jax_source="$(realpath "${1:?usage: probe-emscripten-5.0.3.sh JAX_SOURCE PYODIDE_PYTHON_INCLUDE OUTPUT}")"
pyodide_python_include="$(realpath "${2:?provide Pyodide target Python include directory}")"
probe_output="${3:?provide a new output directory}"
mkdir "$probe_output"
probe_output="$(realpath "$probe_output")"

emcc_version="$(emcc --version)"
if [[ ! $emcc_version =~ [[:space:]]5\.0\.3(-git)?([[:space:]]|$) ]]; then
  printf 'Expected Emscripten 5.0.3, got %s\n' "$emcc_version" >&2
  exit 1
fi
printf '%s\n' "$emcc_version"
target_python_version="$(awk '/^#define PY_VERSION[[:space:]]/ { print $3 }' "$pyodide_python_include/patchlevel.h")"
if [[ $target_python_version != '"3.14.2"' ]]; then
  printf 'Expected Pyodide CPython 3.14.2 headers, got %s\n' "$target_python_version" >&2
  exit 1
fi

printf 'int main() {}\n' > "$probe_output/sdk-smoke.cpp"
em++ -O2 -fwasm-exceptions -mno-tail-call -msimd128 -sSUPPORT_LONGJMP=wasm \
  "$probe_output/sdk-smoke.cpp" -o "$probe_output/sdk-smoke.js"
(cd "$probe_output" && node < sdk-smoke.js)

emcc -fPIC -m32 -I "$pyodide_python_include" \
  -c "$jax_source/jaxlib/wasm/jax_pyinit_stub.c" -o "$probe_output/jax_pyinit_stub.o"
symbols="$(llvm-nm "$probe_output/jax_pyinit_stub.o")"
printf '%s\n' "$symbols"
awk '
  $(NF-1) == "T" && $NF == "PyInit__jax" { init=1 }
  $(NF-1) == "U" && $NF == "Wrapped_PyInit__jax" { wrapped=1 }
  END { exit !(init && wrapped) }
' <<< "$symbols"
