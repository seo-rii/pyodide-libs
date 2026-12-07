"""Test-only initialization for exact Forge JAX and Pyodide SciPy ABIs."""

import ctypes
import json
from pathlib import Path
import struct
import sys


_libraries = []


def pointer_arity(signature):
    if not signature.startswith("int (") or not signature.endswith(")"):
        raise ValueError(f"Expected an f2c int-returning signature: {signature}")
    parameters, depth, start = [], 0, 0
    body = signature[5:-1]
    for index, token in enumerate(body):
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        elif token == "," and not depth:
            parameters.append(body[start:index])
            start = index + 1
        if depth < 0:
            raise ValueError(f"Unbalanced f2c arguments: {signature}")
    parameters.append(body[start:])
    if depth or any(not part.rstrip().endswith("*") and "(*)" not in part for part in parameters):
        raise ValueError(f"Unexpected f2c argument type: {signature}")
    return len(parameters)


def register_forwarders(library, routines):
    if sys.platform != "emscripten" or sys.version_info[:3] != (3, 14, 2) or struct.calcsize("P") != 4:
        raise RuntimeError("This probe requires Pyodide 314.0.7 wasm32")
    import scipy
    from scipy.linalg import cython_blas, cython_lapack
    import jaxlib
    from jaxlib.cpu import _lapack

    if scipy.__version__ != "1.18.0" or jaxlib.__version__ != "0.11.2.dev20260824":
        raise RuntimeError("Unexpected SciPy or Forge jaxlib version")
    if cython_lapack._blas_int_size() != 4:
        raise RuntimeError("Expected the Pyodide 32-bit BLAS integer ABI")
    if _libraries:
        raise RuntimeError("The JAX forwarders are already initialized in this worker")

    routines = json.loads(Path(routines).read_text())
    if len(routines) != 60:
        raise RuntimeError("Wrong forwarder manifest length")
    tables = {"blas": cython_blas.__pyx_capi__, "lapack": cython_lapack.__pyx_capi__}
    bridge = ctypes.CDLL(str(library))
    set_target = bridge.jax_f2c_set_target
    set_target.argtypes = (ctypes.c_uint32, ctypes.c_uint32)
    set_target.restype = ctypes.c_int
    get_name = ctypes.pythonapi.PyCapsule_GetName
    get_name.argtypes = (ctypes.py_object,)
    get_name.restype = ctypes.c_void_p
    get_pointer = ctypes.pythonapi.PyCapsule_GetPointer
    get_pointer.argtypes = (ctypes.py_object, ctypes.c_void_p)
    get_pointer.restype = ctypes.c_void_p
    make_capsule = ctypes.pythonapi.PyCapsule_New
    make_capsule.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    make_capsule.restype = ctypes.py_object

    replacements = []
    for slot, (module, name, arity) in enumerate(routines):
        table = tables[module]
        capsule = table[name]
        address = get_name(capsule)
        signature = ctypes.string_at(address).decode()
        if pointer_arity(signature) != arity:
            raise RuntimeError(f"Wrong Pyodide SciPy signature for {name}: {signature}")
        target = get_pointer(capsule, address)
        if not target or not set_target(slot, target):
            raise RuntimeError(f"Could not register the SciPy target for {name}")
        wrapper = ctypes.cast(getattr(bridge, f"jax_f2c_{name}"), ctypes.c_void_p).value
        if not wrapper:
            raise RuntimeError(f"Could not resolve the Wasm forwarder for {name}")
        replacements.append((table, name, capsule, make_capsule(wrapper, address, None)))

    # Keep the module alive even if initialization passes only part-way.
    _libraries.append(bridge)
    try:
        for table, name, _, replacement in replacements:
            table[name] = replacement
        _lapack.initialize()
    finally:
        for table, name, original, _ in replacements:
            table[name] = original
    assert all(table[name] is original for table, name, original, _ in replacements)
    return len(replacements)
