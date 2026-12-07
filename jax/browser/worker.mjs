import { loadPyodide } from "./pyodide.mjs";

const importCode = `
import json, os, sys
sys.path.insert(0, '/tmp/forge-jax')
os.environ['JAX_PLATFORMS'] = 'cpu'
import jax
import jaxlib
import jax.numpy as jnp
import numpy as np
from pyodide.ffi import can_run_sync
assert jax.__version__ == jaxlib.__version__ == '0.11.2.dev20260824'
json.dumps({'jax': jax.__version__, 'jaxlib': jaxlib.__version__,
            'python': sys.version, 'can_run_sync': can_run_sync()})
`;

const devicePut = `
devices = jax.devices()
assert [d.platform for d in devices] == ['cpu']
x = jax.device_put(np.array([1, 2, 3], dtype=np.int32))
np.testing.assert_array_equal(np.asarray(x), [1, 2, 3])
json.dumps({'devices': str(devices), 'x': np.asarray(x).tolist()})
`;

const openDeviceList = `
from jax._src.lib import xla_client as xc
native = xc.DeviceList(tuple(devices))
assert len(native) == 1 and str(native[0]) == 'cpu:0'
str(native[0])
`;

const probeSum = `
total = int(jnp.arange(5).sum())
assert total == 10
total
`;

const scenarios = {
  iterate: [
    ["device-list", openDeviceList],
    ["iter", "iterator = iter(native)\ntype(iterator).__name__"],
    ["first-next", "str(next(iterator))"],
    ["exhaustion", "assert next(iterator, None) is None\nTrue"],
  ],
  "index-error": [
    ["device-list", openDeviceList],
    ["out-of-range", `
try:
    native[1]
except IndexError:
    pass
else:
    raise AssertionError('did not raise IndexError')
True
`],
  ],
  dispatch: [["sum", probeSum]],
  patched: [
    ["device-list", openDeviceList],
    ["diagnostic-iterator", `
def indexed_iteration(items):
    for i in range(len(items)):
        yield items[i]
xc.DeviceList.__iter__ = indexed_iteration
assert tuple(native) == tuple(devices)
str(tuple(native))
`],
    ["sum", probeSum],
    ["jit-grad", `
def f(a): return jnp.sum(a * a)
g = jax.jit(jax.value_and_grad(f))
value1, grad1 = g(np.array([1, 2, 3], dtype=np.float32))
value2, grad2 = g(np.array([3, 4, 5], dtype=np.float32))
assert grad1.dtype == grad2.dtype == np.dtype('float32')
np.testing.assert_allclose([value1, value2], [14, 50])
np.testing.assert_allclose(grad1, [2, 4, 6])
np.testing.assert_allclose(grad2, [6, 8, 10])
json.dumps([float(value1), float(value2)])
`],
    ["jit-int32", `
h = jax.jit(lambda a: a * jnp.int32(2) + jnp.int32(1))(x)
assert h.dtype == np.dtype('int32')
np.testing.assert_array_equal(h, [3, 5, 7])
json.dumps(np.asarray(h).tolist())
`],
    ["random", `
key = jax.random.key(0)
values = np.asarray(jax.random.uniform(key, (8,)))
assert values.shape == (8,) and np.isfinite(values).all()
np.testing.assert_array_equal(values, jax.random.uniform(key, (8,)))
json.dumps(values.tolist())
`],
    ["lapack", `
matrix = np.array([[4., 1.], [1., 3.]], dtype=np.float32)
rhs = np.array([1., 2.], dtype=np.float32)
solution = jax.jit(jnp.linalg.solve)(matrix, rhs)
np.testing.assert_allclose(solution, np.linalg.solve(matrix, rhs), rtol=1e-5)
json.dumps(np.asarray(solution).tolist())
`],
  ],
};

const probeCapsules = `
import ctypes, json
from scipy.linalg import cython_blas, cython_lapack
get_name = ctypes.pythonapi.PyCapsule_GetName
get_name.argtypes = (ctypes.py_object,)
get_name.restype = ctypes.c_char_p
result = {key: get_name(cython_lapack.__pyx_capi__[key]).decode()
          for key in ('sgetrf', 'sgetrs', 'sgesv')}
result['sgemm'] = get_name(cython_blas.__pyx_capi__['sgemm']).decode()
result['integer_bytes'] = cython_lapack._blas_int_size()
assert all(result[key].startswith('int (') for key in ('sgetrf', 'sgetrs', 'sgesv', 'sgemm'))
assert result['integer_bytes'] == 4
json.dumps(result)
`;

async function fetchInput(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Fixture request failed: ${path} (${response.status})`);
  return response;
}

self.onmessage = async ({ data: { scenario, asyncPython } }) => {
  const record = (stage, details = {}) => postMessage({ scenario, asyncPython, stage, ...details });
  try {
    const pyodide = await loadPyodide({ indexURL: "./" });
    const wheels = await (await fetchInput("./wheel-list.json")).json();
    for (const wheel of scenario === "capsules" ? wheels.slice(0, 2) : wheels) {
      await pyodide.loadPackage(new URL(wheel, self.location.href).href);
    }
    let stages;
    if (scenario === "capsules") {
      stages = [["capsules", probeCapsules]];
    } else {
      const archive = await fetchInput("./forge-source-files.zip");
      pyodide.unpackArchive(await archive.arrayBuffer(), "zip", { extractDir: "/tmp/forge-jax" });
      stages = [["import", importCode], ["device-put", devicePut], ...scenarios[scenario]];
    }
    for (const [stage, code] of stages) {
      record(stage, { status: "started" });
      try {
        const result = asyncPython
          ? await pyodide.runPythonAsync(code)
          : pyodide.runPython(code);
        record(stage, { status: "ok", result });
      } catch (error) {
        record(stage, { status: "failed", error: String(error.message), stack: error.stack });
        break;
      }
    }
  } catch (error) {
    record("harness", { status: "failed", error: String(error.message), stack: error.stack });
  } finally {
    record("done");
  }
};
