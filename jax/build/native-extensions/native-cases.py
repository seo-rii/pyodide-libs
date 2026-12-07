import ctypes
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

from scipy.linalg import cython_blas, cython_lapack, lapack as scipy_lapack

def capsule_snapshot():
    get_name = ctypes.pythonapi.PyCapsule_GetName
    get_name.argtypes = (ctypes.py_object,)
    get_name.restype = ctypes.c_char_p
    return {
        (short, name): (id(capsule), get_name(capsule))
        for short, module in (("blas", cython_blas), ("lapack", cython_lapack))
        for name, capsule in module.__pyx_capi__.items()
    }

before = capsule_snapshot()
assert before["lapack", "sgetrf"][1].startswith(b"int (")
assert before["lapack", "spotrf"][1].startswith(b"int (")
assert before["blas", "strsm"][1].startswith(b"int (")

def attest(extension, digest, directory):
    file = Path(extension.__file__)
    assert file.parent == directory
    assert hashlib.sha256(file.read_bytes()).hexdigest() == digest

def open_module(name, directory):
    spec = importlib.util.spec_from_file_location(name, directory / (name + ".so"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

if mode == "guard":
    native = Path("/tmp/native-jax")
    guard = open_module("cpu_feature_guard", native)
    attest(guard, guard_sha, native)
    assert guard.check_cpu_features() is None
    print(json.dumps({"module": guard.__file__, "native_cpu_guard": True}))
elif mode == "stock":
    native = Path("/tmp/native-jax")
    guard = open_module("cpu_feature_guard", native)
    lapack = open_module("_lapack", native)
    attest(guard, guard_sha, native)
    attest(lapack, lapack_sha, native)
    assert guard.check_cpu_features() is None
    lapack.initialize()
    lapack.initialize()
    registrations = lapack.registrations()
    assert len(registrations) >= 60
    is_valid = ctypes.pythonapi.PyCapsule_IsValid
    is_valid.argtypes = (ctypes.py_object, ctypes.c_char_p)
    is_valid.restype = ctypes.c_int
    assert is_valid(registrations["lapack_sgetrf_ffi"], b"xla._CUSTOM_CALL_TARGET")
    assert is_valid(registrations["lapack_spotrf_ffi"], b"xla._CUSTOM_CALL_TARGET")
    assert capsule_snapshot() == before
    if sparse_sha:
        sparse = open_module("_sparse", native)
        attest(sparse, sparse_sha, native)
        assert is_valid(sparse.registrations()["cpu_csr_sparse_dense_ffi"], b"xla._CUSTOM_CALL_TARGET")
        print(json.dumps({"sparse_module": sparse.__file__, "csr_registration": True}))
    print(json.dumps({"module": lapack.__file__, "registrations": len(registrations), "unchanged_scipy_capsules": len(before), "native_cpu_guard": True}))
else:
    root = Path("/tmp/forge-jax")
    sys.path.insert(0, str(root))
    # Forge's other native extensions still import the newer personality
    # symbol. Only the test process loads the separate diagnostic bridge.
    keep_bridge = ctypes.CDLL("/tmp/personality-bridge.so", mode=ctypes.RTLD_GLOBAL)
    os.environ["JAX_PLATFORMS"] = "cpu"
    import numpy as np
    import jax
    import jax.numpy as jnp
    from jax import export, lax
    from jaxlib import cpu_feature_guard as guard
    from jaxlib.cpu import _lapack as lapack
    assert jax.__version__ == "0.11.2.dev20260824"
    if mode == "hybrid":
        attest(guard, guard_sha, root / "jaxlib")
        attest(lapack, lapack_sha, root / "jaxlib/cpu")
    assert guard.check_cpu_features() is None
    assert jax.devices()[0].platform == "cpu"
    real = np.array([[4., 1., 1.], [1., 3., 0.], [1., 0., 2.]], dtype=np.float32)
    rhs = np.array([1., 2., 3.], dtype=np.float32)

    print(json.dumps({"stage": "solve", "lapack": str(lapack.__file__), "scipy_getrf_signature": before["lapack", "sgetrf"][1].decode()}))
    solve = jax.jit(jnp.linalg.solve)
    x = solve(real, rhs)
    np.testing.assert_allclose(real @ x, rhs, rtol=1e-5, atol=1e-6)
    np.testing.assert_allclose(x, np.linalg.solve(real, rhs), rtol=1e-5, atol=1e-6)
    assert "lapack_sgetrf_ffi" in str(solve.lower(real, rhs).compiler_ir(dialect="stablehlo"))
    chol_fn = jax.jit(jnp.linalg.cholesky)
    chol = chol_fn(real)
    np.testing.assert_allclose(chol @ chol.T, real, rtol=1e-5, atol=1e-6)
    assert "lapack_spotrf_ffi" in str(chol_fn.lower(real).compiler_ir(dialect="stablehlo"))
    q, r = jax.jit(jnp.linalg.qr)(real)
    np.testing.assert_allclose(q @ r, real, rtol=1e-5, atol=1e-6)
    s = jax.jit(lambda a: jnp.linalg.svd(a, compute_uv=False))(real)
    np.testing.assert_allclose(s, np.linalg.svd(real, compute_uv=False), rtol=1e-5, atol=1e-6)
    complex_a = real.astype(np.complex64)
    complex_a[0, 1] += 0.25j
    complex_a[1, 0] -= 0.25j
    ce = jax.jit(jnp.linalg.eigvalsh)(complex_a)
    np.testing.assert_allclose(ce, np.linalg.eigvalsh(complex_a), rtol=1e-5, atol=1e-6)
    with jax.enable_x64():
        d = solve(real.astype(np.float64), rhs.astype(np.float64))
        assert d.dtype == np.float64
        np.testing.assert_allclose(real @ d, rhs, rtol=1e-12, atol=1e-12)
    diagonal = np.array([4, 3, 2], dtype=np.float32)
    off = np.array([1, 1], dtype=np.float32)
    tridiagonal = jax.jit(lax.linalg.tridiagonal_solve)(
        np.r_[0, off].astype(np.float32), diagonal, np.r_[off, 0].astype(np.float32), rhs[:, None]
    )
    tridiagonal_matrix = np.diag(diagonal) + np.diag(off, k=1) + np.diag(off, k=-1)
    np.testing.assert_allclose(tridiagonal_matrix @ tridiagonal, rhs[:, None], rtol=1e-5, atol=1e-6)
    original_lu, _, info = scipy_lapack.sgetrf(real)
    assert info == 0 and original_lu[0, 0] == 4
    np.testing.assert_allclose(jax.grad(lambda z: jnp.sum(solve(real, z)))(rhs),
                               np.linalg.solve(real.T, np.ones_like(rhs)), rtol=1e-5)
    if sparse_sha:
        from jax import ffi
        from jaxlib.cpu import _sparse
        attest(_sparse, sparse_sha, root / "jaxlib/cpu")
        # Use a distinct name to rule out an existing XLA-built-in kernel.
        name = "native_next_cpu_csr_sparse_dense_ffi"
        ffi.register_ffi_target(name, _sparse.registrations()["cpu_csr_sparse_dense_ffi"], platform="cpu")
        csr = jax.jit(ffi.ffi_call(name, jax.ShapeDtypeStruct((3, 2), np.float32)))
        data = np.array([2, 3, -1, 4], dtype=np.float32)
        indptr = np.array([0, 2, 2, 4], dtype=np.int32)
        indices = np.array([0, 2, 1, 2], dtype=np.int32)
        dense_rhs = np.array([[1, 2], [3, 4], [5, 6]], dtype=np.float32)
        ref = np.array([[2, 0, 3], [0, 0, 0], [0, -1, 4]], dtype=np.float32) @ dense_rhs
        np.testing.assert_allclose(csr(data, indptr, indices, dense_rhs), ref)
        assert name in str(csr.lower(data, indptr, indices, dense_rhs).compiler_ir(dialect="stablehlo"))
        print(json.dumps({"native_csr": True, "result": ref.tolist()}))
    stablehlo = export.export(jax.jit(lambda v: v * v))(jax.ShapeDtypeStruct((4,), jnp.float32))
    assert "stablehlo.multiply" in stablehlo.mlir_module()
    assert capsule_snapshot() == before
    print(json.dumps({"native_guard": mode == "hybrid", "native_lapack": mode == "hybrid",
                      "jax": jax.__version__, "unchanged_scipy_capsules": len(before),
                      "checked": ["solve-f32", "solve-f64", "cholesky", "qr", "svd", "eigvalsh-c64", "tridiagonal", "gradient", "stablehlo", "scipy-after-jit"]}))
