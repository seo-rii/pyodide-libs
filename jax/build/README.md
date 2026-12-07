# Bounded native-build probes

Target Pyodide 314.0.7, CPython 3.14.2, wasm32, Emscripten 5.0.3
(`065bfade0ee2c02138b83cb10049d8be95e146b6`), and wheel ABI
`pyemscripten_2026_0_wasm32`. Use Emscripten's compiler and LLVM tools from
the same SDK, for example `emsdk install 5.0.3 && emsdk activate 5.0.3` and
source `emsdk_env.sh`. Make the SDK's `upstream/bin` available on `PATH`
if the environment does not already expose `llvm-nm` and `llvm-ar`.

## Pinned source inputs

Save the following archives under the matching filenames and verify
`sha256sum -c sources.sha256` before unpacking. The selected JAX, XLA, and
LLVM pins come from the [Forge JAX recipe](https://github.com/emscripten-forge/recipes/tree/1616f028ea6e852ad86682f94785a6fda5241bbb/recipes/recipes_wasm/jax).

| Save as | Source |
| --- | --- |
| `jax-source.tar.gz` | [JAX tag emscripten-6x-0.11.2.dev20260824-r2](https://github.com/anutosh491/jax/archive/refs/tags/emscripten-6x-0.11.2.dev20260824-r2.tar.gz) at `cf107153ae460472d4a8ccb426dffd44c8552f95` |
| `xla-source.tar.gz` | [XLA commit 4a3ed06e](https://github.com/anutosh491/xla/archive/4a3ed06eee75b376e9aab20211e5ee600790a498.tar.gz) |
| `llvm-source.tar.gz` | [LLVM 23.1.2](https://github.com/llvm/llvm-project/archive/refs/tags/llvmorg-23.1.2.tar.gz) |
| `pyodide-xbuildenv-314.0.7.tar.bz2` | [Pyodide cross-build environment](https://github.com/pyodide/pyodide/releases/download/314.0.7/xbuildenv-314.0.7.tar.bz2) |

Use the target directory containing the cross environment's CPython 3.14.2
`Python.h` and `patchlevel.h`, not host Python headers.

```sh
./probe-emscripten-5.0.3.sh /path/to/jax /path/to/target/include/python3.14 /tmp/jax-facade-probe
timeout 175s ./probe-llvm-configure.sh /path/to/llvm-project /tmp/jax-llvm-probe
```

The SDK smoke and JAX facade compilation succeeded in the original probe.
Expected `llvm-nm` evidence looks like this.

```text
00000001 T PyInit__jax
         U Wrapped_PyInit__jax
```

The timed LLVM probe exited 124 during CMake feature checks. A direct
single-file attempt without CMake-generated headers also failed at the
expected missing `llvm/Config/llvm-config.h`. Neither result is a complete
cross-build or a source compatibility verdict. The download, SDK environment,
and source extraction can consume multiple GiB even before LLVM compilation.

## Link the facade as an actual Pyodide side module

With Emscripten 5.0.3, Forge's `-shared --oformat=wasm` flags do not build
a loadable module for the unresolved facade. The direct link failed on
`Wrapped_PyInit__jax` even with `-Wl,--no-entry`. Explicit
`-sSIDE_MODULE=2` keeps that symbol as a dynamic import. Keep
`--oformat=wasm` in the Bazel action so its link wrapper can package the
correct output. [pyodide-5.0.3-link.patch](pyodide-5.0.3-link.patch) selects
the 5.0.3 SDK and uses those flags on the pinned JAX source. It is a
wasm32 port ingredient, not a standalone JAX build recipe.

The side-module probe compiles the original `jax_pyinit_stub.c` unchanged.
A separate small C++ provider supplies `Wrapped_PyInit__jax` for this
test only. The stock Pyodide 314.0.7 Chromium Worker loads the provider
globally, imports the facade, exercises a typed C++ exception converted
to Python `IndexError`, and continues to run afterward. This validates the
split-module link and exception round trip, not JAX or XLA itself.

```sh
bash side-module/build.sh /path/to/jax /path/to/target/include/python3.14 /tmp/jax-side-module
node side-module/browser-smoke.mjs /path/to/pyodide-fixture /tmp/jax-side-module
```

Use the `../prepare-fixture.py` runtime files or another verified Pyodide
314.0.7 runtime directory. Run `npm ci` in `jax/` first. The provider is
synthetic and must not be bundled with `jaxlib`.

## Load providers before facades in an installed wheel

Pyodide 314.0.7 eagerly opens `.so` files as it installs a wheel. This can
open a JAX facade before Python has imported `_jax` with `RTLD_GLOBAL`,
leaving its `Wrapped_PyInit` symbol unresolved. The
[lazy extension patch](pyodide-lazy-jaxlib-dynload.patch) gives native
extensions in the Wasm wheel a private `.jax-ext.wasm` suffix and uses
CPython's `ExtensionFileLoader` to load only files in the JAX package.
It retains the original provider-first import and restores the previous
`dlopen` flags afterward. It does not change native desktop wheels or
require a Pyodide runtime patch.

A small wheel built with the exact target SDK reproduced the failure with
eager `.so` loading. A separate probe with the patched package initializer
installed normally on stock Chromium Pyodide, then loaded its provider and
nested facade with no loader errors. The probes use synthetic extensions.
The complete source-built wheel also passed the
[stock session test](../release-check/README.md) with all native modules.

The same miniature link also runs through Bazel 8.7.0 and emsdk 5.0.3.
`--features=wasm_exceptions` selects the correct C++ exception flags. Use
local execution for the C++ actions that access the symlinked SDK repository.
The `.wasm` files emitted by the Bazel rules passed the same browser test.

```sh
bash side-module/build-bazel.sh /path/to/bazel-8.7.0 /path/to/jax /path/to/target/include/python3.14 /path/to/sdk/upstream /tmp/jax-side-bazel
node side-module/browser-smoke.mjs /path/to/pyodide-fixture /tmp/jax-side-bazel/modules
```

## Cross-build an LLVM 23.1.2 target component

The follow-up completed CMake/Ninja configuration and built the real
`LLVMDemangle` archive with Emscripten 5.0.3. It passed a Node demangling
check. Linking that archive into a separate CPython 3.14.2 side module
also passed Chromium checks for two C++ symbols, a native `ValueError`
round trip, and successful execution after the exception. This covers
one LLVM component, not LLVM/MLIR/LLD as required by XLA.

Use a scratch directory with the pinned LLVM project's top-level
contents under `source/` and the official SDK root under `sdk/install/`.
Keep `source/libc/` even for this restricted LLVM build, because the
configure step validates its headers. On Linux x86_64, stage verified
23.1.2 native TableGen tools from Conda Forge (not Emscripten Forge target
archives). Disabling tool installation as well as the `lto` tools avoids a
shared-library target that the Emscripten CMake platform rejects.

```sh
scratch=/path/to/scratch
bash llvm/prepare-host-tools.sh "$scratch/host"
bash llvm/cross-build-demangle.sh "$scratch"
export EM_CONFIG="$scratch/llvm-em-config" EM_CACHE="$scratch/llvm-em-cache"
export PATH="$scratch/sdk/install/emscripten:$scratch/sdk/install/bin:$PATH"
bash llvm/probe-llvm-pyodide.sh "$scratch/source" "$scratch/llvm-wasm-build" /path/to/target/include/python3.14 /path/to/throwaway-pyodide-fixture
```

Use a throwaway copy of the verified runtime fixture for the last step,
which writes `_llvm_pyprobe.so`. The browser setup is the same as above.

The [target component recipe](llvm/target-components/README.md) advances
the same ABI to LLVM Core/AsmParser and MLIR IR/Parser. It stages component
archives only and leaves the full compiler library closure to a larger build.

## Build the complete wheel

1. Make native LLVM/MLIR 23.1.2 and TableGen tools available, then build and
   install target LLVM/MLIR/LLD libraries and MLIR binding sources separately
   using the 5.0.3 toolchain. Keep target LLVM threads off and use PIC.
   Existing matching-version static libraries from Forge 6x are built for
   Emscripten 6.0.8 and are not substitutes for this target. See the
   [pinned Forge LLVM recipe](https://github.com/emscripten-forge/recipes/tree/1616f028ea6e852ad86682f94785a6fda5241bbb/recipes/recipes_wasm/llvm).
2. Adapt Forge's `configure_llvm.py` and the JAX/XLA Bazel 8.7 toolchain
   configuration for 5.0.3 and the Pyodide CPython and NumPy target headers.
   Check the WASM side-module link flags rather than inheriting the 6.x ones.
3. Match Pyodide SciPy's f2c BLAS/LAPACK calling convention and test ordinary
   C++ exception translation, not just the happy path. Build matching JAX
   and native `jaxlib` distributions with the actual Pyodide platform tag
   at build time. Retagging the Forge wheel does not change its ABI.
4. Verify native iteration and Python exceptions, then JIT, differentiation,
   seeded random, LAPACK and StableHLO in the real Chromium Worker. A
   successful import or build is not a substitute.

For the pinned source build, apply the JAX side-module link, SciPy f2c,
[build-time platform tag](jax-pyodide-platform-tag.patch), and
[lazy extension](pyodide-lazy-jaxlib-dynload.patch) patches to the JAX
checkout in that order. Apply the
[installed LLVM only](xla-installed-llvm-only.patch) and
[BF16 storage](xla-wasm-bf16-storage-copy.patch) patches to the XLA
checkout. Run Bazel 8.7 with the JAX module pointing at that XLA checkout
and the matching installed LLVM repository. The real output target is
`//jaxlib/wasm:jaxlib_wheel_wasm32` with
`--//jaxlib/tools:platform_tag=pyemscripten_2026_0_wasm32`.

The [installed LLVM bridge patch](llvm/configure-llvm-pyodide-native-archives.patch)
applies to Forge's pinned `configure_llvm.py`. Pass the required host
archive names with `--required-native-archives`. The pinned graph needs
`libLLVMTableGen.a` on the host only. Its Bazel wrapper has no valid
target link to the host archive. The host HLO operation generator also
needs the native MLIR development headers and native `libMLIRTableGen.a`.
For Linux x86-64 these files are in the pinned Conda Forge MLIR 23.1.2
package `mlir-23.1.2-h02f0aee_0.conda`, with SHA-256
`647dc58dd60e4ee6837fef7799f9322bd45d251e03fbd010648bf06b5714fdaf`.
Do not use target MLIR headers or Wasm archives for that host generator.
Generate the production bridge only after building and checking the
target archives. A successful configured query does not mean that
archive bytes are present or linkable.

For the Wasm target, pass the wasm32 memref layout from Forge patch 0006
to both the MLIR runtime source build and its callers. The separate Forge
patch 0008 is unnecessary here. The genuine, unpatched `MLIRIR` archive
built with `LLVM_ENABLE_THREADS=0` returns false for multithreading even
after explicit requests to enable it, and imports no thread functions.
