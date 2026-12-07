#include <unwind.h>

// Test-only: both SDKs use the one-phase Wasm personality with this signature.
// The spelling changed between Emscripten 5.0.3 and 6.0.8. Do not ship this
// bridge as a substitute for rebuilding compiler-generated Wasm objects.
extern _Unwind_Reason_Code _Unwind_CallPersonality(void *exception);

_Unwind_Reason_Code __gxx_wasm_personality_v0(void *exception) {
  return _Unwind_CallPersonality(exception);
}
