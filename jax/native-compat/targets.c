#include <stdint.h>

_Static_assert(sizeof(void *) == 4, "requires Wasm32");
static const unsigned jax_f2c_count = 60;
__attribute__((visibility("hidden"))) uint32_t jax_f2c_targets[60];

int jax_f2c_set_target(unsigned slot, uint32_t target) {
  if (slot >= jax_f2c_count || !target) return 0;
  if (jax_f2c_targets[slot] && jax_f2c_targets[slot] != target) return 0;
  jax_f2c_targets[slot] = target;
  return 1;
}
