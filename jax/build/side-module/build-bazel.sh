#!/usr/bin/env bash
# Exercise JAX's Bazel linker shape without building XLA. Linux x86_64 only.
set -euo pipefail

bazel="$(realpath "${1:?usage: build-bazel.sh BAZEL JAX_SOURCE PYODIDE_HEADERS EMSDK_UPSTREAM NEW_OUTPUT}")"
jax_source="$(realpath "${2:?provide the pinned JAX source directory}")"
export JAX_WASM_PYTHON_INCLUDE="$(realpath "${3:?provide the Pyodide CPython target headers}")"
export JAX_WASM_EMSDK="$(realpath "${4:?provide the 5.0.3 SDK root with bin/ and emscripten/}")"
output="${5:?provide a new output directory}"
recipe="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

sdk_version="$(<"$JAX_WASM_EMSDK/emscripten/emscripten-version.txt")"
if [[ $("$bazel" --version) != 'bazel 8.7.0' ]] || \
   [[ ! $sdk_version =~ ^5\.0\.3(-git)?$ ]] || \
   ! grep -Eq '^#define PY_VERSION[[:space:]]+"3\.14\.2"$' "$JAX_WASM_PYTHON_INCLUDE/patchlevel.h"; then
    printf 'Use Bazel 8.7.0, Emscripten 5.0.3 and Pyodide CPython 3.14.2 headers\n' >&2
    exit 1
fi
mkdir "$output"
output="$(realpath "$output")"
mkdir "$output/project" "$output/modules"
cp "$recipe/bazel/BUILD.bazel" "$recipe/bazel/MODULE.bazel" "$recipe/probe-provider.cc" \
    "$jax_source/jaxlib/wasm/jax_pyinit_stub.c" "$jax_source/jaxlib/wasm/repositories.bzl" \
    "$output/project/"
cd "$output/project"

# The installed SDK repo holds directory symlinks. Use local execution for
# just the C++ actions that access it, leaving other Bazel actions sandboxed.
"$bazel" --batch --output_user_root="$output/bazel-root" build --jobs="${PROBE_JOBS:-2}" \
    --strategy=CppCompile=local --strategy=CppLink=local --features=wasm_exceptions \
    --repo_env=JAX_WASM_PYTHON_INCLUDE --repo_env=JAX_WASM_EMSDK //:provider //:facade

cp bazel-bin/facade/facade_side_module.wasm "$output/modules/_jax.so"
cp bazel-bin/provider/provider_side_module.wasm "$output/modules/libjax_probe_provider.so"
