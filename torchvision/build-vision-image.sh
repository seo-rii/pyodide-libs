#!/usr/bin/env bash
set -euo pipefail
work=$(cd "$(dirname "$0")" && pwd)
source "$work/emsdk/emsdk_env.sh"
export EM_CACHE="$work/em-cache"
export TMPDIR="$work"
headers="$work/headers/torch/include"
pythonheaders="$work/xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14"
vision="$work/vision-0.28.0/torchvision/csrc/io/image"
ports="$EM_CACHE/sysroot/lib/wasm32-emscripten/pic"
webp="$work/libwebp-1.6.0/src"
mkdir -p "$work/build/image"
cd "$work/build/image"
mapfile -t units < <(find "$vision" -maxdepth 3 \( -name '*.cpp' -o -name '*.c' \) -not -path '*/hip/*' | sort)
cat > build.ninja <<NINJA
rule compile_cpp
  command = em++ -std=c++20 -O2 -DNDEBUG -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -fvisibility=default -DPNG_FOUND=1 -DJPEG_FOUND=1 -DWEBP_FOUND=1 -I "$headers" -I "$headers/torch/csrc/api/include" -I "$pythonheaders" -I "$webp" -c \$in -o \$out
rule compile_c
  command = emcc -std=gnu11 -O2 -DNDEBUG -fPIC -sSUPPORT_LONGJMP=wasm -fvisibility=default -c \$in -o \$out
rule link
  command = em++ -O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2 \$in "$work/modules/_C.so" "$work/build/webp/libwebp.a" "$work/build/webp/libsharpyuv.a" "$ports/libpng-legacysjlj.a" "$ports/libjpeg.a" "$ports/libz.a" -o \$out
NINJA
objects=()
for unit in "${units[@]}"; do
  object="${unit#"$vision"/}"
  object="${object//\//_}.o"
  if [[ "$unit" == *.c ]]; then
    printf 'build %s: compile_c %s\n' "$object" "$unit" >> build.ninja
  else
    printf 'build %s: compile_cpp %s\n' "$object" "$unit" >> build.ninja
  fi
  objects+=("$object")
done
printf 'build image.so: link %s\ndefault image.so\n' "${objects[*]}" >> build.ninja
ninja -j4
