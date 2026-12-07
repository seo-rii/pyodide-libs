#!/usr/bin/env bash
# The Python wheel is independent of the native jaxlib cross-build.
set -euo pipefail

# Keep the venv entry point instead of resolving its interpreter symlink.
python="$(realpath -s "${1:?usage: build-pure-jax.sh HOST_PYTHON JAX_SOURCE_TAR_GZ NEW_OUTPUT}")"
archive="$(realpath "${2:?provide the pinned JAX source archive}")"
output="${3:?provide a new wheel output directory}"
printf '75c28008831e4c89fb0890d873140542c0af5e5dac2b9c24cd12e9e3febb1b66  %s\n' "$archive" \
    | sha256sum --check -
mkdir "$output"
output="$(realpath "$output")"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
tar -xf "$archive" --strip-components=1 -C "$scratch"

export WHEEL_VERSION_SUFFIX="${JAX_PYODIDE_VERSION_SUFFIX:-.dev20260824}"
export JAX_GIT_HASH=cf107153ae460472d4a8ccb426dffd44c8552f95
export SOURCE_DATE_EPOCH=1787529600
"$python" -m build --no-isolation --wheel --outdir "$output" "$scratch"
