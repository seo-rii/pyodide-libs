#!/usr/bin/env bash
# Fetch the exact native tools, not incompatible Emscripten Forge target libraries.
set -euo pipefail
umask 077
if [[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ]]; then
  echo 'This helper stages Linux x86_64 native tools only.' >&2
  exit 2
fi
out="${1:?Usage: prepare-host-tools.sh EMPTY_HOST_PREFIX}"
mkdir -p "$out"
out=$(realpath "$out")
if [[ -n "$(ls -A "$out")" ]]; then
  echo 'Expected an empty host prefix.' >&2
  exit 2
fi
fetch_dir=$(mktemp -d)
trap 'rm -rf -- "$fetch_dir"' EXIT
while read -r package digest path_spec; do
  curl --silent --show-error --fail --location --retry 2 \
    "https://conda.anaconda.org/conda-forge/linux-64/$package" -o "$fetch_dir/$package"
  printf '%s  %s\n' "$digest" "$fetch_dir/$package" | sha256sum --check -
  IFS=',' read -ra paths <<< "$path_spec"
  unzip -p "$fetch_dir/$package" 'pkg-*.tar.zst' \
    | tar --zstd -x -C "$out" --wildcards "${paths[@]}"
  rm "$fetch_dir/$package"
done <<'PACKAGES'
llvm-tools-23-23.1.2-h7399f5f_0.conda acafb69ba2ebd71e3addb64e779ebb6a6335c14676b0b26ae3ab3bb011623673 bin/llvm-tblgen-23
mlir-23.1.2-h02f0aee_0.conda 647dc58dd60e4ee6837fef7799f9322bd45d251e03fbd010648bf06b5714fdaf bin/mlir-tblgen,bin/mlir-pdll,bin/mlir-linalg-ods-yaml-gen
libllvm23-23.1.2-h474f4eb_0.conda 253a11a58756a3584c72c625752fb6ccf0a8885815f3e911f05731cfc24ea0ed lib/libLLVM.so.*
libxml2-16-2.15.4-hbdfff7e_2.conda 0dbba1ec4b3fb306f20fd976dbefa2112ba5b36bbcebe720abecb03c1c9d1701 lib/libxml2.so.*
libiconv-1.18-h0cb94f2_3.conda f943117edb9cd4d9c61cc972eee5a34291dc55ea7a6e9e38da104995841cbcb6 lib/libiconv.so.*
liblzma-5.8.3-hb03c661_1.conda 9787df8c22a59c9a70d3e5a10db9ad663485e75e9ccc3f09bd092cb7b95e0dab lib/liblzma.so.*
libzlib-1.3.2-hc0fcb76_4.conda 0b0ff174da9faea7d76cbb844cc6bc566a1bb2ab7a03d1d4d2959ea984d247c3 lib/libz.so.*
zstd-1.5.7-hb78ec9c_7.conda 47d682b9f6d6ec9eb1a6e6c3e75ea6273e899e78fb7fc59f81d39745009fbc60 lib/libzstd.so.*
PACKAGES
ln -s llvm-tblgen-23 "$out/bin/llvm-tblgen"
ln -s llvm-tblgen-23 "$out/bin/llvm-min-tblgen"
for tool in llvm-tblgen mlir-tblgen mlir-pdll mlir-linalg-ods-yaml-gen; do
  printf '%s ' "$tool"
  version=$("$out/bin/$tool" --version)
  [[ "$version" == *'LLVM version 23.1.2'* ]]
  printf '%s\n' "$version"
done
printf 'def PyodideToolchainProbe { int Version = 2312; }\n' > "$fetch_dir/probe.td"
"$out/bin/llvm-tblgen" --dump-json "$fetch_dir/probe.td" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["PyodideToolchainProbe"]["Version"] == 2312; print("TableGen produced the expected record.")'
