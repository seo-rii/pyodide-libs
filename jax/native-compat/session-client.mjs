import { createPythonSession } from 'wasm-idle';

const basedir = '/tmp/jax-session-forge';
const inputs = ['forge-source.zip', 'personality-bridge.so'];
const workspacePath = 'jax-native-probe';
const boot = (mode) => `
import ctypes, os, pathlib, runpy, sys, zipfile
import numpy as np
import scipy.linalg
import ml_dtypes
import opt_einsum

probe_dir = pathlib.Path('${workspacePath}').resolve()
with zipfile.ZipFile(probe_dir / 'forge-source.zip') as archive:
    archive.extractall('${basedir}')
sys.path.insert(0, '${basedir}')
os.environ['JAX_PLATFORMS'] = 'cpu'
exception_bridge = ctypes.CDLL(str(probe_dir / 'personality-bridge.so'), mode=ctypes.RTLD_GLOBAL)
${mode === 'rebuilt-lapack' ? `
import hashlib, shutil
from scipy.linalg import cython_blas, cython_lapack
shutil.copyfile(probe_dir / '_lapack.so', '${basedir}/jaxlib/cpu/_lapack.so')
before = [(m.__pyx_capi__, dict(m.__pyx_capi__)) for m in (cython_blas, cython_lapack)]
from jaxlib.cpu import _lapack
_lapack.initialize()
assert all(current[name] is original for current, saved in before for name, original in saved.items())
assert pathlib.Path(_lapack.__file__).read_bytes() == (probe_dir / '_lapack.so').read_bytes()
print('rebuilt LAPACK SHA-256', hashlib.sha256(pathlib.Path(_lapack.__file__).read_bytes()).hexdigest())
` : `
register = runpy.run_path(str(probe_dir / 'register-forwarders.py'))['register_forwarders']
assert register(probe_dir / 'jax-f2c.so', probe_dir / 'routines.json') == 60
print('native F2C registered')
`}

import jax
import jax.numpy as jnp
from jax._src.lib import xla_client as xc
assert jax.__version__ == '0.11.2.dev20260824' and jax.default_backend() == 'cpu'
native = xc.DeviceList(tuple(jax.devices()))
assert tuple(native) == tuple(jax.devices())
print('original DeviceList iterator exhausted normally')
`;

function expect(condition, message) {
  if (!condition) throw new Error(message);
}

window.runJaxSessionProbe = async (mode) => {
  const results = [];
  const stateLostEvents = [];
  const runtimeRoot = new URL('/runtime/', location.href);
  const python = {
    loaderKey: 'local-jax-native-probe-stock-pyodide-314.0.7',
    async loader({ asset, signal }) {
      const response = await fetch(new URL(asset, runtimeRoot), { signal });
      if (!response.ok) throw new Error(`Unknown test runtime file ${asset}: HTTP ${response.status}`);
      return { data: await response.arrayBuffer(), mimeType: response.headers.get('Content-Type') };
    },
  };
  const session = await createPythonSession({
    runtimeAssets: { rootUrl: runtimeRoot.href, python },
    // This is a local compatibility fixture, not a production quota change.
    workspaceLimits: { maxFileBytes: 60 * 1024 * 1024, maxTotalBytes: 64 * 1024 * 1024 },
    onStateLost: event => stateLostEvents.push(event),
  });
  async function cell(name, source, expectedError) {
    let output = '';
    const value = await session.execute(source, {
      cellId: name, timeoutMs: 90_000, onStream: event => { output += event.text; },
    });
    results.push({ name, output, ...value });
    expect(value.cellId === name, `${name} cell identity`);
    expect(!value.stateLost, `${name} unexpectedly discarded the worker`);
    expect(expectedError ? value.status === 'error' && value.error?.ename === expectedError
      : value.status === 'ok', `${name}: ${JSON.stringify(value)}`);
    return value;
  }
  try {
    await cell('stock-control', 'import jax', 'ModuleNotFoundError');
    const experiment = [...inputs, ...(mode === 'rebuilt-lapack' ? ['_lapack.so']
      : ['jax-f2c.so', 'routines.json', 'register-forwarders.py'])];
    const files = await Promise.all(experiment.map(async name => {
      const response = await fetch('/experiment/' + name);
      if (!response.ok) throw new Error(`Could not load experimental fixture ${name}`);
      return { path: `${workspacePath}/${name}`, content: new Uint8Array(await response.arrayBuffer()) };
    }));
    await session.writeFiles(files);
    await cell('bootstrap', boot(mode));
    await cell('persistent-vectors', `
a = np.array([[4., 1., 1.], [1., 3., 0.], [1., 0., 2.]], dtype=np.float32)
b = np.array([1., 2., 3.], dtype=np.float32)
x = jax.jit(jnp.linalg.solve)(a, b)
np.testing.assert_allclose(a @ x, b, rtol=1e-5, atol=1e-6)
q, r = jax.jit(jnp.linalg.qr)(a)
np.testing.assert_allclose(q @ r, a, rtol=1e-5, atol=1e-6)
svd = jax.jit(lambda t: jnp.linalg.svd(t, compute_uv=False))
np.testing.assert_allclose(svd(a), np.linalg.svd(a, compute_uv=False), rtol=1e-5)
assert 'lapack_sgetrf_ffi' in str(jax.jit(jnp.linalg.solve).lower(a, b).compiler_ir(dialect='stablehlo'))
`);
    await cell('native-error', 'native[1]', 'IndexError');
    await cell('recover-and-differentiate', `
value, gradient = jax.jit(jax.value_and_grad(lambda t: jnp.sum(t * t)))(b)
assert float(value) == 14.0
np.testing.assert_array_equal(gradient, [2, 4, 6])
np.testing.assert_allclose(a @ x, b, rtol=1e-5, atol=1e-6)
from jax import export
exported = export.export(jax.jit(lambda t: t * t + 1))(jax.ShapeDtypeStruct((3,), jnp.float32))
assert 'stablehlo.multiply' in exported.mlir_module()
print('native error preserved cell state, JIT gradient and StableHLO export passed')
`);
    await session.restart();
    const restarted = await cell('restart-stock-control', 'import jax', 'ModuleNotFoundError');
    expect(restarted.executionCount === 1, 'restart did not reset execution count');
    await cell('no-state-leak', "assert 'a' not in globals() and 'x' not in globals()");
    await session.writeFiles(files);
    await cell('rebootstrap', boot(mode));
    await cell('second-worker', 'assert int(jnp.arange(5).sum()) == 10');
    expect(stateLostEvents.length === 0, 'unexpected crash, interrupt, or timeout');
    return { ok: true, results, stateLostEvents };
  } catch (error) {
    return { ok: false, error: String(error.stack || error), results, stateLostEvents };
  } finally {
    await session.dispose();
  }
};
