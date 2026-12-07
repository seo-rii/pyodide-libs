#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s WORK_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
work=$(realpath -- "$1")
sdk=$(realpath -- "$2")
source="$work/ffmpeg-7.1.6"
prefix="$work/ffmpeg-prefix"
build="$work/ffmpeg-build"
if [[ -f "$sdk/emscripten/emcc" ]]; then
    emscripten="$sdk/emscripten"
    llvm_bin="$sdk/bin"
    export EM_CONFIG="$work/ffmpeg-emscripten-config"
    python3 - "$sdk" "$EM_CONFIG" <<'PY'
from pathlib import Path
import shutil
import sys

sdk, config = map(Path, sys.argv[1:])
node = shutil.which("node")
if not node:
    sys.exit("Node.js is required by Emscripten.")
config.write_text(
    f"LLVM_ROOT = {str(sdk / 'bin')!r}\n"
    f"BINARYEN_ROOT = {str(sdk)!r}\n"
    f"NODE_JS = {[node]!r}\n"
)
PY
else
    emscripten="$sdk/upstream/emscripten"
    llvm_bin="$sdk/upstream/bin"
fi
export EM_CACHE="$work/ffmpeg-em-cache"
export TMPDIR="$work"
export SOURCE_DATE_EPOCH=1796161123
version=$("$emscripten/emcc" --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3, got %s\n' "${version%%$'\n'*}" >&2
    exit 2
fi

mkdir -p "$build"
cd "$build"
target_flags="-O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -ffile-prefix-map=$work=. -ffile-prefix-map=$sdk=./emsdk"
if ! "$source/configure" \
    --prefix="$prefix" --target-os=none --arch=wasm32 --cpu=generic \
    --enable-cross-compile --cc="$emscripten/emcc" --cxx="$emscripten/em++" \
    --ar="$llvm_bin/llvm-ar" --nm="$llvm_bin/llvm-nm" --ranlib="$llvm_bin/llvm-ranlib" \
    --disable-autodetect --disable-network --disable-pthreads --disable-asm \
    --disable-runtime-cpudetect --disable-stripping --disable-debug --disable-doc \
    --disable-programs --disable-postproc --disable-everything --enable-pic \
    --disable-shared --enable-static \
    --enable-protocol=file \
    --enable-demuxer=wav,flac,mp3,aac,mov,matroska,ogg,avi \
    --enable-muxer=wav,flac,adts,mp4,ipod,matroska,avi \
    --enable-decoder='pcm_*,flac,mp3,mp3float,aac,alac,opus,vorbis,h264,hevc,mjpeg,mpeg4,vp8,vp9,rawvideo' \
    --enable-encoder='pcm_*,flac,aac,alac,mjpeg,mpeg4,rawvideo' \
    --enable-parser=aac,flac,mpegaudio,h264,hevc,mjpeg,mpeg4video,vp8,vp9 \
    --enable-filter=aresample,aformat,anull,atrim,scale,format,crop,transpose,hflip,vflip,null,trim \
    --extra-cflags="$target_flags" --extra-ldflags='-fwasm-exceptions -sSUPPORT_LONGJMP=wasm'; then
    printf 'See %s/ffbuild/config.log\n' "$build" >&2
    exit 1
fi

# This macro is bundled by the public avutil_configuration() API.
python3 - "$build/config.h" "$work" "$sdk" <<'PY'
from pathlib import Path
import re
import sys

path, work, sdk = sys.argv[1:]
config = Path(path)
lines = config.read_text().splitlines(keepends=True)
macros = [index for index, line in enumerate(lines) if line.startswith("#define FFMPEG_CONFIGURATION ")]
if len(macros) != 1:
    sys.exit("Expected exactly one FFMPEG_CONFIGURATION definition.")

prefixes = {work: ".", sdk: "./emsdk"}
paths = sorted(prefixes, key=len, reverse=True)
macro, = macros
lines[macro] = re.sub("|".join(map(re.escape, paths)), lambda match: prefixes[match[0]], lines[macro])
config.write_text("".join(lines))
PY
make install-headers
make -j "${BUILD_JOBS:-3}"

# FFmpeg stays dynamically replaceable in the wheel. Keep the complete public
# API and component registries in one side module instead of embedding FFmpeg
# code in the TorchCodec side module.
mkdir -p "$prefix/lib"
archives=()
for lib in avdevice avfilter avformat avcodec swresample swscale avutil; do
    archives+=("lib$lib/lib$lib.a")
done
"$emscripten/emcc" -O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=1 \
    -Wl,--whole-archive "${archives[@]}" -Wl,--no-whole-archive \
    -o "$prefix/lib/libtorchcodec_ffmpeg.wasm"
