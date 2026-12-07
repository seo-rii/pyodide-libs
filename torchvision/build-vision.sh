#!/usr/bin/env bash
set -euo pipefail
work=$(cd "$(dirname "$0")" && pwd)
source "$work/emsdk/emsdk_env.sh"
export EM_CACHE="$work/em-cache"
export TMPDIR="$work"
headers="$work/headers/torch/include"
pythonheaders="$work/xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14"
vision="$work/vision-0.28.0/torchvision/csrc"
mkdir -p "$work/build/ops"
cd "$work/build/ops"
mapfile -t units < <(find "$vision/ops" -maxdepth 3 -name '*.cpp' -not -path '*/cuda/*' -not -path '*/hip/*' | sort)
units+=("$vision/vision.cpp")
cat > build.ninja <<NINJA
rule compile
  command = em++ -std=c++20 -O2 -DNDEBUG -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -fvisibility=default -I "$headers" -I "$headers/torch/csrc/api/include" -I "$pythonheaders" -c \$in -o \$out
rule link
  command = em++ -O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 \$in "$work/modules/_C.so" -o \$out
NINJA
objects=()
for unit in "${units[@]}"; do
  object="${unit#"$vision"/}"
  object="${object//\//_}.o"
  printf 'build %s: compile %s\n' "$object" "$unit" >> build.ninja
  objects+=("$object")
done
printf 'build _C.so: link %s\ndefault _C.so\n' "${objects[*]}" >> build.ninja
ninja -j4
