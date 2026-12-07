#!/usr/bin/env bash
# Usage: prepare-inputs.sh JAX_PORT_REPO_ROOT NEW_STAGING_DIR VERIFIED_FIXTURE_DIRECTORY
set -euo pipefail
umask 077
repo=$(realpath "${1:?expected pyodide-libs repository}")
mkdir "${2:?expected non-existing staging directory}"
work=$(realpath "$2")
fixture=$(realpath "${3:?expected verified fixture directory}")
cd "$work"
fetch() {
  local label=$1 hash=$2 url=$3 fallback=${4:-}
  curl -fLsS --retry 2 --max-time 120 "$url" -o "$label" ||
    curl -fLsS --retry 1 --max-time 120 "${fallback:?no fallback URL}" -o "$label"
  printf '%s  %s\n' "$hash" "$label" | sha256sum -c -
}
stage() {
  local dir=$1 label=$2
  shift 2
  fetch "$label" "$@"
  mkdir "$dir"
  tar -xf "$label" -C "$dir" --strip-components=1
}
stage source jax-source.tar.gz 75c28008831e4c89fb0890d873140542c0af5e5dac2b9c24cd12e9e3febb1b66 \
  https://codeload.github.com/anutosh491/jax/tar.gz/refs/tags/emscripten-6x-0.11.2.dev20260824-r2
stage xla xla-source.tar.gz 67f41596e06f8bd906f21168f047270a5444a4847fbe4a92fe391d19cd3164e7 \
  https://codeload.github.com/anutosh491/xla/tar.gz/4a3ed06eee75b376e9aab20211e5ee600790a498
stage nanobind nanobind.tar.gz 99fea0ea1c61b94a02811f7ad4915e70145b8acdb4b65bb67a4e56981d1f7d32 \
  https://codeload.github.com/wjakob/nanobind/tar.gz/e2dc00f7a34f935c6cf91948776d59c4709e9fe6
stage abseil abseil-cpp-20260526.0.tar.gz 6e1aee535473414164bf83e4ebc40240dec71a4701f8a642d906e95bea1aea0c \
  https://github.com/abseil/abseil-cpp/releases/download/20260526.0/abseil-cpp-20260526.0.tar.gz
stage robin-map robin-map.tar.gz a8424ad3b0affd4c57ed26f0f3d8a29604f0e1f2ef2089f497f614b1c94c7236 \
  https://codeload.github.com/Tessil/robin-map/tar.gz/refs/tags/v1.3.0
commit=ea13a98decd497a8c5588fb5de71b57bcf10d864
eigen="gitlab.com/libeigen/eigen/-/archive/$commit/eigen-$commit.tar.gz"
stage eigen eigen.tar.gz 35c6126e246585d9cf6600b65471582c2701aae64b784a6fd19168a90cfc841e \
  "https://storage.googleapis.com/mirror.tensorflow.org/$eigen" "https://$eigen"
fetch xbuildenv-314.0.7.tar.bz2 9d69e6cd67d36ecb97c02c2df4ba4fbc4a66c81e3bb9edda48f57483d3ce9bc9 \
  https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.bz2
tar -xf xbuildenv-314.0.7.tar.bz2

# Validate the NumPy wheel against the exact Pyodide lockfile, then use only
# target headers. The Python host's installed NumPy is not a valid input.
printf '%s  %s\n' 5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010 "$fixture/pyodide-lock.json" | sha256sum -c -
wheel=$(python3 - "$fixture" <<'PY'
import hashlib, json, sys
from pathlib import Path

fixture = Path(sys.argv[1])
lock = json.loads((fixture / 'pyodide-lock.json').read_text())['packages']['numpy']
path = fixture / lock['file_name']
assert hashlib.sha256(path.read_bytes()).hexdigest() == lock['sha256']
print(path)
PY
)
unzip -q "$wheel" 'numpy/_core/include/*' -d numpy
patch --batch -p1 -d source < "$repo/jax/build/scipy-f2c-subroutines.patch"
patch --batch -p1 -d abseil < source/third_party/absl/btree.patch
patch --batch -p1 -d abseil < source/third_party/absl/raw_hash_set.patch
