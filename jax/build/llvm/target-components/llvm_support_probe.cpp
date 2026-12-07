#include "llvm/ADT/APInt.h"
#include "llvm/ADT/ArrayRef.h"
#include "llvm/ADT/SmallString.h"
#include "llvm/Support/SHA256.h"
#include <array>
#include <cstdio>
#include <string>

int main() {
  llvm::APInt left(192, "340282366920938463463374607431768211456", 10);
  llvm::SmallString<64> result;
  (left * llvm::APInt(192, 3)).toString(result, 10, false);
  if (result != "1020847100762815390390123822295304634368") return 1;

  const std::array<uint8_t, 3> bytes = {'a', 'b', 'c'};
  const auto sha = llvm::SHA256::hash(bytes);
  const char digits[] = "0123456789abcdef";
  std::string hex;
  for (const uint8_t value : sha) {
    hex += digits[value >> 4];
    hex += digits[value & 15];
  }
  if (hex != "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    return 2;
  std::puts("LLVM Support performed 192-bit arithmetic and SHA-256");
  return 0;
}
