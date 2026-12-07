#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [[ $# != 2 ]]; then
  printf 'Usage: %s WORK_DIRECTORY EMSDK_5_0_3_DIRECTORY\n' "$0" >&2
  exit 2
fi
mkdir -p "$1"
work=$(cd "$1" && pwd)
emsdk=$(cd "$2" && pwd)
if [[ -n "$(ls -A "$work")" ]]; then
  printf 'Expected an empty build directory: %s\n' "$work" >&2
  exit 2
fi

ln -s "$emsdk" "$work/emsdk"
export TMPDIR="$work"
export EM_CACHE="$work/em-cache"
source "$work/emsdk/emsdk_env.sh"
compiler_version=$(em++ --version)
if [[ "${compiler_version%%$'\n'*}" != *'5.0.3 ('* ]]; then
  printf 'The build requires Emscripten 5.0.3.\n' >&2
  exit 2
fi
printf '%s\n' "${compiler_version%%$'\n'*}"

fetch() {
  local source_url=$1
  local digest=$2
  local destination=$3
  curl --fail --silent --show-error --location --retry 2 "$source_url" -o "$destination"
  printf '%s  %s\n' "$digest" "$destination" | sha256sum -c -
}

fetch https://codeload.github.com/pytorch/vision/tar.gz/refs/tags/v0.28.0 \
  ecc4451241c8eeadc0c88213bd65c7932c9622d1d0034254b938f25362283ee9 "$work/vision.tar.gz"
fetch https://github.com/mmtftr/pyodide-pytorch/releases/download/torch-2.13.0-pyodide-314.0.2-r7/torch-2.13.0%2Bpyodide314.0.2.r7-cp314-cp314-pyemscripten_2026_0_wasm32.whl \
  074e99919ddc271a0e955c90dac57a0aab5569db5bcf3ae0941b75e11b8a5e69 "$work/torch.whl"
fetch https://download-r2.pytorch.org/whl/cpu/torch-2.13.0%2Bcpu-cp314-cp314-manylinux_2_28_x86_64.whl \
  d20fa53ee744502fa4c69818a720b05ca0d37abd055d4f6e66cae155114bc691 "$work/torch-host.whl"
fetch https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.gz \
  682bc46d63b860cbc17af17531718dd741d0b9e68de598874280f06706f7d58d "$work/xbuildenv.tar.gz"

tar -xzf "$work/vision.tar.gz" -C "$work"
tar -xzf "$work/xbuildenv.tar.gz" -C "$work"
python3 - "$work" <<'PY'
from pathlib import Path
import sys
from zipfile import ZipFile

work = Path(sys.argv[1])
with ZipFile(work / "torch-host.whl") as wheel:
    wheel.extractall(work / "headers", (name for name in wheel.namelist() if name.startswith("torch/include/")))
with ZipFile(work / "torch.whl") as wheel:
    modules = work / "modules"
    modules.mkdir()
    (modules / "_C.so").write_bytes(wheel.read("torch/_C.so"))
PY
patch --batch -p1 -d "$work/headers/torch/include" < "$here/port-headers.patch"
for name in build-vision.sh build-codecs.sh build-vision-image.sh pack-vision.py; do
  cp "$here/$name" "$work/$name"
done
bash "$work/build-vision.sh"
bash "$work/build-codecs.sh"
bash "$work/build-vision-image.sh"
python3 "$work/pack-vision.py"
