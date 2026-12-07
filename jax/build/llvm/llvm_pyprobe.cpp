#define PY_SSIZE_T_CLEAN
#include "Python.h"
#include "llvm/Demangle/Demangle.h"
#include <cstdlib>
#include <stdexcept>

static PyObject *demangle(PyObject *, PyObject *arg) {
  const char *text = PyUnicode_AsUTF8(arg);
  if (!text)
    return nullptr;
  try {
    char *result = llvm::itaniumDemangle(text);
    if (!result)
      throw std::invalid_argument("invalid LLVM Itanium symbol");
    PyObject *value = PyUnicode_FromString(result);
    std::free(result);
    return value;
  } catch (const std::invalid_argument &error) {
    PyErr_SetString(PyExc_ValueError, error.what());
    return nullptr;
  }
}

static PyMethodDef methods[] = {
    {"demangle", demangle, METH_O, "Demangle an Itanium C++ symbol using LLVM."},
    {nullptr, nullptr, 0, nullptr},
};
static PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_llvm_pyprobe", nullptr, -1, methods,
    nullptr, nullptr, nullptr, nullptr,
};

extern "C" PyObject *PyInit__llvm_pyprobe() { return PyModule_Create(&module); }
