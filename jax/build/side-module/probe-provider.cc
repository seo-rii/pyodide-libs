#include <Python.h>
#include <stdexcept>

namespace {
PyObject* square(PyObject*, PyObject* arg) {
  return PyNumber_Multiply(arg, arg);
}

// Force a native exception to cross a separate frame before CPython sees it.
__attribute__((noinline)) void check_index(long index) {
  if (index != 0) throw std::out_of_range("native probe index");
}

PyObject* checked_index(PyObject*, PyObject* arg) {
  const long index = PyLong_AsLong(arg);
  if (PyErr_Occurred()) return nullptr;
  try {
    check_index(index);
  } catch (const std::out_of_range& error) {
    PyErr_SetString(PyExc_IndexError, error.what());
    return nullptr;
  }
  return PyLong_FromLong(index);
}

PyMethodDef methods[] = {
    {"square", square, METH_O, nullptr},
    {"checked_index", checked_index, METH_O, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef module = {PyModuleDef_HEAD_INIT, "_jax", nullptr, -1, methods};
}  // namespace

PyMODINIT_FUNC Wrapped_PyInit__jax(void) { return PyModule_Create(&module); }
