#include "mlir/IR/BuiltinOps.h"
#include "mlir/IR/MLIRContext.h"
#include "mlir/IR/Verifier.h"
#include "mlir/Parser/Parser.h"
#include <cstdio>

int main() {
  mlir::MLIRContext context(mlir::MLIRContext::Threading::DISABLED);
  context.allowUnregisteredDialects();
  auto module = mlir::parseSourceString<mlir::ModuleOp>(R"ir(module {
    "next.scale"() : () -> ()
    "next.scale"() : () -> ()
  })ir", &context);
  if (!module || mlir::failed(mlir::verify(*module))) return 1;
  unsigned count = 0;
  module->walk([&](mlir::Operation *op) {
    if (op->getName().getStringRef() == "next.scale") ++count;
  });
  if (count != 2) return 2;
  std::puts("MLIR Core parsed, verified, and visited two real operations");
  return 0;
}
