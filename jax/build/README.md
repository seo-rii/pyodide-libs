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

## Work remaining for an actual wheel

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
