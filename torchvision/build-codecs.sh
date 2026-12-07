#!/usr/bin/env bash
set -euo pipefail
work=$(cd "$(dirname "$0")" && pwd)
source "$work/emsdk/emsdk_env.sh"
export EM_CACHE="$work/em-cache"
export TMPDIR="$work"
test -f "$work/libwebp-1.6.0.tar.gz" || curl --fail --silent --show-error --location https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz -o "$work/libwebp-1.6.0.tar.gz"
printf '%s  %s\n' e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564 "$work/libwebp-1.6.0.tar.gz" | sha256sum -c -
tar -xzf "$work/libwebp-1.6.0.tar.gz" -C "$work"
emcmake cmake -S "$work/libwebp-1.6.0" -B "$work/build/webp" -GNinja -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_C_FLAGS="-fwasm-exceptions -sSUPPORT_LONGJMP=wasm"   -DWEBP_USE_THREAD=OFF -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF -DWEBP_BUILD_VWEBP=OFF -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF -DWEBP_BUILD_EXTRAS=OFF -DWEBP_BUILD_WEBP_JS=OFF
ninja -C "$work/build/webp" -j2 webp
embuilder --pic build libjpeg libpng-legacysjlj
