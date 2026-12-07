import { createPythonSession } from 'wasm-idle';

const startJax = `
import jax
import jaxlib
import jax.numpy as jnp
import numpy as np
assert jax.__version__ == jaxlib.__version__
assert jax.default_backend() == 'cpu'
print('jax', jax.__version__)
`;

window.verifyJaxWheels = async (mode) => {
  const runtime = new URL('/runtime/', location.href);
  const cells = [];
  const stateLostEvents = [];
  const session = await createPythonSession({
    runtimeAssets: { rootUrl: runtime.href, python: {
      loaderKey: `jax-wheel-qualification-${mode}`,
      async loader({ asset, signal }) {
        const response = await fetch(new URL(asset, runtime), { signal });
        if (!response.ok) throw new Error(`${asset}: HTTP ${response.status}`);
        return { data: await response.arrayBuffer(), mimeType: response.headers.get('Content-Type') };
      },
    } },
    onStateLost: event => stateLostEvents.push(event),
  });
  async function cell(name, code, error) {
    let output = '';
    await window.logWheelStage({ name, started: true });
    const result = await session.execute(code, {
      timeoutMs: 160_000, cellId: name, onStream(event) { output += event.text; },
    });
    cells.push({ ...result, output });
    await window.logWheelStage({ name, result, output });
    const expected = error ? result.status === 'error' && result.error?.ename === error : result.status === 'ok';
    if (!expected || result.stateLost || result.cellId !== name) throw new Error(JSON.stringify(result));
    return result;
  }
  try {
    await cell('cold', `
import importlib.util, sys
assert sys.version_info[:3] == (3, 14, 2)
assert importlib.util.find_spec('jax') is None
`);
    if (mode !== 'pair') {
      const unavailable = await cell('jax-unavailable', 'import jax', 'ModuleNotFoundError');
      if (mode === 'pure-only' && !unavailable.error.evalue.includes('jaxlib')) {
        throw new Error('The pure wheel did not reach the expected missing jaxlib import');
      }
      await cell('stdlib-recovery', 'from collections import Counter\nassert Counter("jax")["j"] == 1');
    } else {
      await cell('normal-wheel-install', startJax);
      await cell('jit-grad-lapack', `
m = np.array([[4., 1.], [1., 3.]], dtype=np.float32)
b = np.array([1., 2.], dtype=np.float32)
solution = jax.jit(jnp.linalg.solve)(m, b)
np.testing.assert_allclose(m @ solution, b, rtol=1e-5, atol=1e-6)
chol = jax.jit(jnp.linalg.cholesky)(m)
np.testing.assert_allclose(chol @ chol.T, m, rtol=1e-5)
value, gradient = jax.jit(jax.value_and_grad(lambda x: jnp.sum(x * x)))(b)
assert float(value) == 5.
np.testing.assert_allclose(gradient, [2., 4.])
`);
      await cell('seeded-random-and-sparse', `
from jax.experimental.sparse import BCOO
from jaxlib.cpu import _sparse
assert _sparse.registrations()
sample = jax.jit(lambda key: jax.random.normal(key, (8,), dtype=jnp.float32))
key = jax.random.key(2026)
next_key, subkey = jax.random.split(key)
first = np.asarray(sample(subkey))
np.testing.assert_array_equal(first, np.asarray(sample(subkey)))
assert np.isfinite(first).all()
assert not np.array_equal(first, np.asarray(sample(next_key)))
sparse_matrix = BCOO.fromdense(jnp.array([[1., 0.], [0., 3.]], dtype=jnp.float32))
sparse_input = jnp.array([1., 2.], dtype=jnp.float32)
np.testing.assert_allclose(jax.jit(lambda x: sparse_matrix @ x)(sparse_input), [1., 6.])
`);
      await cell('bf16-broadcast', `
import ml_dtypes
ones = jnp.ones((4, 3), dtype=jnp.bfloat16)
assert ones.dtype == jnp.bfloat16
np.testing.assert_array_equal(np.asarray(ones).view(np.uint16), np.full((4, 3), 0x3f80, np.uint16))
broadcast = jax.jit(lambda x: jnp.broadcast_to(x, (4, 3)))
for bits in (0x3fa0, 0x8000, 0x7fc1):
    scalar = np.asarray(bits, dtype=np.uint16).view(ml_dtypes.bfloat16)
    result = broadcast(scalar)
    assert result.dtype == jnp.bfloat16
    np.testing.assert_array_equal(np.asarray(result).view(np.uint16), np.full((4, 3), bits, np.uint16))
`);
      await cell('native-index-error', `
from jax._src.lib import xla_client as xc
devices = xc.DeviceList(tuple(jax.devices()))
assert tuple(devices) == tuple(jax.devices())
devices[len(devices)]
`, 'IndexError');
      await cell('recovery-and-export', `
import asyncio
from jax import export
await asyncio.sleep(0)
np.testing.assert_allclose(m @ solution, b, rtol=1e-5, atol=1e-6)
op = export.export(jax.jit(lambda x: x * x + 1))(jax.ShapeDtypeStruct((2,), jnp.float32))
assert 'stablehlo.multiply' in op.mlir_module()
assert int(jnp.arange(5).sum()) == 10
`);
      await session.restart();
      const first = await cell('restart-install', startJax + "\nassert 'solution' not in globals()\n");
      if (first.executionCount !== 1) throw new Error('Restart did not reset the count');
    }
    if (stateLostEvents.length) throw new Error(`Worker lost state: ${JSON.stringify(stateLostEvents)}`);
    return { ok: true, cells };
  } catch (error) {
    return { ok: false, error: String(error.stack || error), cells, stateLostEvents };
  } finally {
    await session.dispose();
  }
};
