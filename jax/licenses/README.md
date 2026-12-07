# Third-party JAX patch notices

The patch files listed below include source context from the pinned upstream
projects. The license copies in this directory apply to the respective
upstream portions. Each patch records this port's modifications.

## JAX

The patches modify the [pinned JAX source](https://github.com/anutosh491/jax/tree/cf107153ae460472d4a8ccb426dffd44c8552f95)
under [Apache-2.0](JAX-LICENSE). The upstream notices credit the JAX Authors
for `jaxlib/init.py` and `jaxlib/setup.py` (2018) and `jaxlib/cpu/lapack.cc`
and `jaxlib/jax.bzl` (2021).

| Patch | Changes |
| --- | --- |
| [pyodide-5.0.3-link](../build/pyodide-5.0.3-link.patch) | Pins Emscripten 5.0.3 and updates Wasm side-module link flags. |
| [scipy-f2c-subroutines](../build/scipy-f2c-subroutines.patch) | Matches the return types of Pyodide SciPy's BLAS and LAPACK subroutines. |
| [jax-pyodide-platform-tag](../build/jax-pyodide-platform-tag.patch) | Lets the Wasm wheel build select the Pyodide platform tag. |
| [pyodide-lazy-jaxlib-dynload](../build/pyodide-lazy-jaxlib-dynload.patch) | Defers loading Wasm extensions until Python imports them. |

## XLA

The patches modify the [pinned XLA source](https://github.com/anutosh491/xla/tree/4a3ed06eee75b376e9aab20211e5ee600790a498)
under [Apache-2.0](XLA-LICENSE). The upstream notices credit the OpenXLA
Authors for `xla/backends/cpu/codegen/ir_compiler.cc` (2017) and
`third_party/extensions/llvm.bzl` (2026).

| Patch | Changes |
| --- | --- |
| [xla-installed-llvm-only](../build/xla-installed-llvm-only.patch) | Uses the preinstalled LLVM archives without compiling another copy. |
| [xla-wasm-bf16-storage-copy](../build/xla-wasm-bf16-storage-copy.patch) | Lowers storage-only BF16 copies to equivalent integer operations on Wasm. |

## Emscripten Forge

[configure-llvm-pyodide-native-archives](../build/llvm/configure-llvm-pyodide-native-archives.patch)
modifies the [pinned JAX recipe's `configure_llvm.py`](https://github.com/emscripten-forge/recipes/blob/1616f028ea6e852ad86682f94785a6fda5241bbb/recipes/recipes_wasm/jax/configure_llvm.py)
to keep native-only LLVM archives separate from target Wasm archives. The
[BSD-3-Clause license copy](Emscripten-Forge-LICENSE) retains the upstream
copyright notice.
