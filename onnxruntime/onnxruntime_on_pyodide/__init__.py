"""Run a subset of ONNX CPU models with ONNX Runtime on Pyodide."""

from collections.abc import Iterable, Mapping
import ctypes as _c
from os import PathLike
from pathlib import Path
import weakref

import numpy as np

__all__ = ["InferenceError", "Session", "runtime_version"]


class InferenceError(RuntimeError):
    """The native ONNX Runtime rejected a model or inference request."""


_lib = _c.CDLL(str(Path(__file__).with_name("libonnxruntime_pyodide.wasm")))
_handle = _c.c_void_p
_pointer = _c.POINTER(_handle)
_size = _c.c_size_t
_shape = _c.POINTER(_c.c_int64)
_names = _c.POINTER(_c.c_char_p)


def _bind(name, result_type, *argtypes):
    function = getattr(_lib, "pw_ort_" + name)
    function.restype = result_type
    function.argtypes = argtypes
    return function


def _status_function(name, *args):
    return _bind(name, _c.c_int, *args, _c.POINTER(_c.c_char), _size)


_version = _bind("version", _c.c_char_p)
_open = _status_function("open", _c.c_char_p, _size, _pointer)
_close = _bind("close", None, _handle)
_output_count = _status_function("output_count", _handle, _c.POINTER(_size))
_output_name = _status_function("output_name", _handle, _size, _pointer)
_free_name = _bind("free_name", None, _handle)
_tensor = _status_function("tensor", _handle, _handle, _size, _shape, _size, _c.c_int, _pointer)
_run = _status_function("run", _handle, _names, _pointer, _size, _names, _size, _pointer)
_tensor_info = _status_function(
    "tensor_info", _handle, _pointer, _c.POINTER(_size), _c.POINTER(_size), _c.POINTER(_c.c_int)
)
_tensor_data = _status_function("tensor_data", _handle, _handle, _size, _shape, _pointer)
_free_info = _bind("free_info", None, _handle)
_free_value = _bind("free_value", None, _handle)

_native_dtypes = {
    1: np.dtype("float32"),
    2: np.dtype("uint8"),
    3: np.dtype("int8"),
    4: np.dtype("uint16"),
    5: np.dtype("int16"),
    6: np.dtype("int32"),
    7: np.dtype("int64"),
    9: np.dtype("bool"),
    10: np.dtype("float16"),
    11: np.dtype("float64"),
    12: np.dtype("uint32"),
    13: np.dtype("uint64"),
}
_dtype_codes = {dtype: code for code, dtype in _native_dtypes.items()}


def runtime_version() -> str:
    """Return the version reported by the native runtime."""
    return _version().decode("ascii")


def _checked(function, *args):
    error = _c.create_string_buffer(2048)
    if function(*args, error, len(error)):
        raise InferenceError(error.value.decode("utf-8", errors="replace"))


def _encode_names(names):
    encoded = []
    for name in names:
        if not isinstance(name, str) or not name or "\x00" in name:
            raise ValueError("ONNX tensor names must be nonempty strings without NUL characters")
        encoded.append(name.encode("utf-8"))
    return (_c.c_char_p * len(encoded))(*encoded)


def _copy_tensor(value):
    info, rank, size, native_type = _handle(), _size(), _size(), _c.c_int()
    try:
        _checked(_tensor_info, value, _c.byref(info), _c.byref(rank), _c.byref(size), _c.byref(native_type))
        dtype = _native_dtypes.get(native_type.value)
        if dtype is None:
            raise InferenceError(f"Unsupported ONNX output element type {native_type.value}")
        shape = (_c.c_int64 * rank.value)()
        data = _handle()
        _checked(_tensor_data, value, info, rank.value, shape, _c.byref(data))
        if size.value == 0:
            return np.empty(tuple(shape), dtype=dtype)
        storage = (_c.c_ubyte * (size.value * dtype.itemsize)).from_address(data.value)
        return np.frombuffer(storage, dtype=dtype).reshape(tuple(shape)).copy()
    finally:
        if info:
            _free_info(info)


class Session:
    """Own an ONNX CPU session backed by the packaged Wasm side module."""

    def __init__(self, model: str | PathLike | bytes):
        graph = model if isinstance(model, bytes) else Path(model).read_bytes()
        self._handle = _handle()
        _checked(_open, graph, len(graph), _c.byref(self._handle))
        self._finalize = weakref.finalize(self, _close, self._handle)
        try:
            output_count = _size()
            _checked(_output_count, self._handle, _c.byref(output_count))
            names = []
            for index in range(output_count.value):
                name = _handle()
                try:
                    _checked(_output_name, self._handle, index, _c.byref(name))
                    names.append(_c.string_at(name).decode("utf-8"))
                finally:
                    if name:
                        _free_name(name)
            self.output_names = tuple(names)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Free the native session. This method may be called repeatedly."""
        self._finalize()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def run(
        self, inputs: Mapping[str, np.ndarray], *, output_names: Iterable[str] | None = None
    ) -> dict[str, np.ndarray]:
        """Return copied output tensors in model order or a specified order."""
        if not self._finalize.alive:
            raise RuntimeError("The ONNX Runtime session is closed")
        if isinstance(output_names, str):
            raise TypeError("Output names must be an iterable of names such as ['output']")
        input_names = tuple(inputs)
        names = self.output_names if output_names is None else tuple(output_names)
        if not names or len(set(names)) != len(names):
            raise ValueError("Select at least one unique output")
        input_keys = _encode_names(input_names)
        output_keys = _encode_names(names)
        arrays = [np.require(inputs[name], requirements=["C", "A", "W"]) for name in input_names]
        tensor_inputs = (_handle * len(input_names))()
        tensor_outputs = (_handle * len(names))()
        try:
            for index, array in enumerate(arrays):
                code = _dtype_codes.get(array.dtype)
                if code is None:
                    raise ValueError(f"Unsupported NumPy input dtype {array.dtype}")
                shape = (_c.c_int64 * array.ndim)(*array.shape)
                tensor = _handle()
                _checked(
                    _tensor, self._handle, array.ctypes.data, array.nbytes,
                    shape, array.ndim, code, _c.byref(tensor),
                )
                tensor_inputs[index] = tensor
            _checked(
                _run, self._handle, input_keys, tensor_inputs, len(input_names),
                output_keys, len(names), tensor_outputs,
            )
            return {name: _copy_tensor(output) for name, output in zip(names, tensor_outputs, strict=True)}
        finally:
            for values in (tensor_inputs, tensor_outputs):
                for value in values:
                    if value:
                        _free_value(value)
