#include "llvm/AsmParser/Parser.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/LLVMContext.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/Verifier.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"
#include <cstdio>
#include <exception>
#include <stdexcept>
#include <utility>

static std::pair<unsigned, unsigned> inspect(llvm::StringRef source) {
  llvm::LLVMContext context;
  llvm::SMDiagnostic diagnostic;
  auto module = llvm::parseAssemblyString(source, diagnostic, context);
  if (!module || llvm::verifyModule(*module))
    throw std::invalid_argument("LLVM rejected IR");
  unsigned adds = 0, muls = 0;
  for (const auto &function : *module)
    for (const auto &block : function)
      for (const auto &instruction : block) {
        adds += instruction.getOpcode() == llvm::Instruction::Add;
        muls += instruction.getOpcode() == llvm::Instruction::Mul;
      }
  return {adds, muls};
}

#ifdef LLVM_IR_PYTHON_SIDE_MODULE
#include <Python.h>
static PyObject *probe_inspect(PyObject *, PyObject *argument) {
  if (!PyUnicode_Check(argument)) {
    PyErr_SetString(PyExc_TypeError, "expected LLVM assembly text");
    return nullptr;
  }
  Py_ssize_t length;
  const char *text = PyUnicode_AsUTF8AndSize(argument, &length);
  if (!text) return nullptr;
  try {
    const auto [adds, muls] = inspect(llvm::StringRef(text, length));
    return Py_BuildValue("II", adds, muls);
  } catch (const std::invalid_argument &error) {
    PyErr_SetString(PyExc_ValueError, error.what());
    return nullptr;
  }
}
static PyMethodDef methods[] = {
    {"inspect_ir", probe_inspect, METH_O, "Return LLVM add/mul counts."},
    {nullptr, nullptr, 0, nullptr},
};
static PyModuleDef module = {PyModuleDef_HEAD_INIT, "_llvm_pyprobe", nullptr, -1, methods};
PyMODINIT_FUNC PyInit__llvm_pyprobe(void) { return PyModule_Create(&module); }
#else
int main() {
  const auto counts = inspect(R"ir(define i32 @accumulate(i32 %a, i32 %b) {
entry:
  %sum = add i32 %a, %b
  %scaled = mul i32 %sum, 2
  ret i32 %scaled
})ir");
  if (counts != std::pair<unsigned, unsigned>{1, 1}) return 1;
  bool error_caught = false;
  try { (void)inspect("not LLVM IR"); }
  catch (const std::invalid_argument &) { error_caught = true; }
  if (!error_caught || inspect("define void @ok() { ret void }").first != 0) return 2;
  std::puts("LLVM Core parsed, verified, and visited real i32 IR");
  return 0;
}
#endif
