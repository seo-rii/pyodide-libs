# Validate normally installed JAX wheels

The pure Python JAX wheel builds separately from target `jaxlib`. This
directory checks the two wheels before trying the real Pyodide package
loader and the published wasm-idle 1.6.0 PythonSession. It does not use
the Forge personality bridge, a native module replacement at runtime, or
the JavaScript or Wasm capsule adapters from the diagnostic paths.

With CPython 3.14.2, `build`, setuptools and wheel installed in an isolated
host virtual environment, build JAX from the exact pinned JAX source archive:

```sh
bash jax/release-check/build-pure-jax.sh /path/to/venv/bin/python \
  /path/to/jax-source.tar.gz /path/to/new-wheel-directory
```

Keep the same local version suffix for both source builds. This script
defaults to `.dev20260824`, matching the Forge source authors' pin, and
accepts `JAX_PYODIDE_VERSION_SUFFIX` for a deliberately distinct build.
Its result is a `jax` Python wheel, not `jaxlib` and not an installable
JAX environment by itself.

Prepare the verified fixture. It also contains the old Forge diagnostic
archive, but this runner serves only the stock Pyodide files and wheels
from the fixture, never the Forge archive.

```sh
test_root=$(mktemp -d)
mkdir "$test_root/app"
python3 jax/prepare-fixture.py --output "$test_root/fixture"
npm --prefix "$test_root/app" install --ignore-scripts --save-exact \
  wasm-idle@1.6.0 @wasm-idle/core@1.6.0 vite@8.3.3 playwright-core@1.63.0
npx --prefix "$test_root/app" playwright-core install --only-shell chromium
node jax/release-check/stock-session.mjs "$test_root/app" "$test_root/fixture"
node jax/release-check/stock-session.mjs "$test_root/app" "$test_root/fixture" /path/to/jax.whl
node jax/release-check/stock-session.mjs "$test_root/app" "$test_root/fixture" /path/to/jax.whl /path/to/jaxlib.whl
```

The three runs are negative control (no JAX), pure-only control (the actual
JAX wheel loads, then correctly reports that `jaxlib` is missing), and the
pair. The pair must have the same declared version. The audit checks the
archive filename and internal tags, sizes and `RECORD` hashes, and the Wasm
format and presence of every pinned deferred extension. Those checks do
not certify an ABI on their own.
In the last run the actual wheel filenames must be fetched through normal
package loading. JIT differentiation, solve, seeded random, sparse matrix
multiplication, BF16 broadcast including payloads, native exception recovery,
StableHLO export, and Worker restart must all work. No release claim follows
from a passed control.
