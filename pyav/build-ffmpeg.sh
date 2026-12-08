#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s WORK_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
mkdir -p -- "$1"
work=$(realpath -- "$1")
sdk=$(realpath -- "$2")
release=ffmpeg-8.1.4
archive="$work/$release.tar.xz"
source="$work/$release"
prefix="$work/ffmpeg-prefix"
build="$work/ffmpeg-build"
namespace_header="$prefix/include/pyav_ffmpeg_symbols.h"

if [[ ! -f "$archive" ]]; then
    curl --retry 3 --fail --silent --show-error --location --max-time 120 \
        "https://ffmpeg.org/releases/$release.tar.xz" -o "$archive"
fi
printf '%s  %s\n' 8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac "$archive" | sha256sum --check -
mkdir -- "$build"
tar -xJf "$archive" -C "$work"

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
export SOURCE_DATE_EPOCH=1796060900
version=$("$emscripten/emcc" --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3, got %s\n' "${version%%$'\n'*}" >&2
    exit 2
fi

cd -- "$build"
target_flags="-O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -ffile-prefix-map=$work=. -ffile-prefix-map=$sdk=./emsdk"
if ! "$source/configure" \
    --prefix="$prefix" --target-os=none --arch=wasm32 --cpu=generic \
    --enable-cross-compile --cc="$emscripten/emcc" --cxx="$emscripten/em++" \
    --ar="$llvm_bin/llvm-ar" --nm="$llvm_bin/llvm-nm" --ranlib="$llvm_bin/llvm-ranlib" \
    --disable-autodetect --disable-network --disable-pthreads --disable-asm \
    --disable-runtime-cpudetect --disable-stripping --disable-debug --disable-doc \
    --disable-programs --disable-everything --enable-pic \
    --disable-shared --enable-static \
    --enable-protocol=file \
    --enable-demuxer=wav,flac,mp3,aac,mov,matroska,ogg,avi,image2 \
    --enable-muxer=wav,flac,adts,mp4,ipod,matroska,avi,image2 \
    --enable-decoder='pcm_*,flac,mp3,mp3float,aac,alac,opus,vorbis,h264,hevc,mjpeg,mpeg4,vp8,vp9,rawvideo,png' \
    --enable-encoder='pcm_*,flac,aac,alac,mjpeg,mpeg4,rawvideo,png' \
    --enable-parser=aac,flac,mpegaudio,h264,hevc,mjpeg,mpeg4video,vp8,vp9,png \
    --enable-filter=aresample,aformat,anull,atrim,volume,loudnorm,scale,format,crop,transpose,hflip,vflip,null,trim \
    --extra-cflags="$target_flags" --extra-ldflags='-fwasm-exceptions -sSUPPORT_LONGJMP=wasm'; then
    printf 'See %s/ffbuild/config.log\n' "$build" >&2
    exit 1
fi

# avutil_configuration() exposes this string. Keep machine paths out of the wheel.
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
libraries=(avdevice avfilter avformat avcodec swresample swscale avutil)
archives=()
for library in "${libraries[@]}"; do
    archives+=("lib$library/lib$library.a")
done

# Emscripten resolves global imports before local dependencies. Prefix FFmpeg
# symbols so PyAV can coexist with a different FFmpeg major in another wheel.
# Clang renames the compiled externals while preserving FFmpeg's macro aliases.
make -j "${BUILD_JOBS:-3}" ECFLAGS=-O0
"$llvm_bin/llvm-nm" --extern-only --defined-only --just-symbol-name "${archives[@]}" |
    awk '/^[A-Za-z][A-Za-z0-9_]*$/' | LC_ALL=C sort -u > ffmpeg-symbols.txt
grep -qx avcodec_version ffmpeg-symbols.txt
grep -qx avformat_open_input ffmpeg-symbols.txt
awk '{ print "#pragma redefine_extname " $0 " pyav_ffmpeg_" $0 }' ffmpeg-symbols.txt > "$namespace_header"

make clean
make -j "${BUILD_JOBS:-3}" ECFLAGS="-include $namespace_header"
"$llvm_bin/llvm-nm" --extern-only --defined-only --just-symbol-name "${archives[@]}" |
    awk '/^[A-Za-z][A-Za-z0-9_]*$/ && !/^pyav_ffmpeg_/' | LC_ALL=C sort -u > unprefixed-symbols.txt
if [[ -s unprefixed-symbols.txt ]]; then
    printf 'FFmpeg namespace is incomplete. See %s/unprefixed-symbols.txt\n' "$build" >&2
    exit 1
fi

# Bundle all seven APIs into one dynamically replaceable FFmpeg side module.
mkdir -p -- "$prefix/lib/pkgconfig"
"$emscripten/emcc" -O2 -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=1 \
    -Wl,--whole-archive "${archives[@]}" -Wl,--no-whole-archive \
    -o "$prefix/lib/libpyav_ffmpeg.wasm"
for library in "${libraries[@]}"; do
    sed -E -e 's/^Libs:.*/Libs: -L${libdir} -l:libpyav_ffmpeg.wasm/' \
        -e 's/^Cflags:.*/Cflags: -I${includedir} -include ${includedir}\/pyav_ffmpeg_symbols.h/' \
        "lib$library/lib$library.pc" > "$prefix/lib/pkgconfig/lib$library.pc"
done
