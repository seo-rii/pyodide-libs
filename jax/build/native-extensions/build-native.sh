#!/usr/bin/env bash
# Usage: build-native.sh STAGED_INPUT_DIRECTORY OFFICIAL_EMSCRIPTEN_5_0_3_SDK_ROOT
set -euo pipefail
umask 077
w=$(realpath "${1:?expected verified staged input directory}")
sdk=$(realpath "${2:?expected SDK directory containing bin and emscripten}")
here=$(cd "$(dirname "$0")" && pwd)
export PATH="$sdk/emscripten:$sdk/bin:$PATH"
export EM_CONFIG="$w/native-em-config"
export EM_CACHE="$w/native-em-cache"
export EMCC_CORES="${EMCC_CORES:-2}"
node=$(command -v node)
cat > "$EM_CONFIG" <<CONFIG
LLVM_ROOT = '$sdk/bin'
BINARYEN_ROOT = '$sdk'
NODE_JS = '$node'
CONFIG
version=$(em++ --version)
printf '%s\n' "$version"
grep -Eq '5[.]0[.]3(-git)? ' <<< "$version"
emcmake cmake -S "$here" -B "$w/native-build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY -DINPUTS="$w"
cmake --build "$w/native-build" --target cpu_feature_guard _lapack _sparse -j "${BUILD_JOBS:-3}"
ls -lh "$w/native-build/modules"
file "$w/native-build/modules/"*.so
