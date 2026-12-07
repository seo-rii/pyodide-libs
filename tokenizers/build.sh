#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 ]]; then
    printf 'Usage: %s EMPTY_BUILD_DIRECTORY EMSCRIPTEN_5_0_3_SDK_ROOT\n' "$0" >&2
    exit 2
fi
if [[ $(uname -s)-$(uname -m) != Linux-x86_64 ]]; then
    printf 'The build recipe uses a Linux x86_64 host.\n' >&2
    exit 2
fi

recipe=$(cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -- "$2")
if [[ -x "$sdk/upstream/emscripten/emcc" ]]; then
    sdk="$sdk/upstream"
fi
mkdir -p -- "$1"
cd -- "$1"
work=$PWD
if [[ -n "$(ls -A)" ]]; then
    printf 'Expected an empty build directory.\n' >&2
    exit 2
fi

pin() {
    local name=$1 url=$2 sha256=$3
    curl --retry 3 --fail --silent --show-error --location --max-time 240 "$url" -o "$name"
    printf '%s  %s\n' "$sha256" "$name" | sha256sum --check -
}

pin tokenizers-0.22.2.tar.gz \
    https://files.pythonhosted.org/packages/73/6f/f80cfef4a312e1fb34baf7d85c72d4411afde10978d4657f8cdd811d3ccc/tokenizers-0.22.2.tar.gz \
    473b83b915e547aa366d1eee11806deaf419e17be16310ac0a14077f1e28f917
pin xbuildenv-314.0.7.tar.gz \
    https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.gz \
    682bc46d63b860cbc17af17531718dd741d0b9e68de598874280f06706f7d58d
rust_std=rust-std-1.94.1-wasm32-unknown-emscripten
pin "$rust_std.tar.xz" "https://static.rust-lang.org/dist/$rust_std.tar.xz" \
    0eeaa7e1472d08f41f936c166a3f7b461e37457ff092d9bb6aa43a2289ecff77
tar -xzf tokenizers-0.22.2.tar.gz
tar -xzf xbuildenv-314.0.7.tar.gz
tar -xJf "$rust_std.tar.xz"

export RUSTUP_TOOLCHAIN=1.94.1
host_sysroot=$(rustc --print sysroot)
mkdir -p sysroot/lib/rustlib
ln -s "$host_sysroot/lib/rustlib/x86_64-unknown-linux-gnu" sysroot/lib/rustlib/
ln -s "$work/$rust_std/rust-std-wasm32-unknown-emscripten/lib/rustlib/wasm32-unknown-emscripten" sysroot/lib/rustlib/

export PATH="$sdk/emscripten:$sdk/bin:$PATH"
export EM_CONFIG="$work/emscripten-config"
python3.14 - "$sdk" "$EM_CONFIG" <<'PY'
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

# Keep the host linker out of the compiler wrappers used for target crates.
cat > host-gcc <<'EOF'
#!/usr/bin/env bash
unset COMPILER_PATH LIBRARY_PATH GCC_EXEC_PREFIX LD
export PATH=/usr/bin:/bin
exec /usr/bin/gcc "$@"
EOF
chmod 700 host-gcc

export EM_CACHE="$work/em-cache"
export TMPDIR="$work/tmp"
export PYODIDE_ROOT="$work/xbuildenv/pyodide-root"
export CARGO_BUILD_JOBS="${BUILD_JOBS:-2}"
export CARGO_TARGET_DIR="$work/target"
export CARGO_BUILD_BUILD_DIR="$work/target"
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER="$work/host-gcc"
export HOST_CC=/usr/bin/gcc HOST_CXX=/usr/bin/g++
cargo_sources=$(realpath -m -- "${CARGO_HOME:-$HOME/.cargo}")
export CFLAGS_wasm32_unknown_emscripten="-ffile-prefix-map=$work=. -ffile-prefix-map=$cargo_sources=./cargo"
export CXXFLAGS_wasm32_unknown_emscripten="$CFLAGS_wasm32_unknown_emscripten -fexceptions -fwasm-exceptions"
export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=8 CARGO_PROFILE_RELEASE_DEBUG=0
export CARGO_TARGET_WASM32_UNKNOWN_EMSCRIPTEN_RUSTFLAGS="--sysroot $work/sysroot -C link-arg=-sSIDE_MODULE=2 -C link-arg=-fwasm-exceptions --remap-path-prefix=$work=. --remap-path-prefix=$cargo_sources=./cargo"
export PYO3_BUILD_EXTENSION_MODULE=1
export SOURCE_DATE_EPOCH=1796688000
unset RUSTC_WRAPPER

mkdir -p "$TMPDIR" "$EM_CACHE" "$work/dist"
version=$(emcc --version)
if ! grep -Eq '\b5\.0\.3(-git)?([[:space:]]|$)' <<< "$version"; then
    printf 'Expected Emscripten 5.0.3, got %s\n' "${version%%$'\n'*}" >&2
    exit 2
fi
patch --batch --fuzz=0 -p1 -d tokenizers-0.22.2 < "$recipe/emscripten.patch"
python3.14 "$recipe/collect-licenses.py" "$work/tokenizers-0.22.2"
cd tokenizers-0.22.2
pyodide build --no-isolation --skip-emscripten-install -C maturin.build-args=--locked --outdir "$work/dist"
