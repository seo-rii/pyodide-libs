#ifndef PYODIDE_AER_SERIAL_OMP_H
#define PYODIDE_AER_SERIAL_OMP_H

#if !defined(__EMSCRIPTEN__) || defined(_OPENMP)
#error "This header is only for Aer builds without OpenMP on Emscripten."
#endif

inline int omp_get_max_threads() { return 1; }
inline int omp_get_num_procs() { return 1; }
inline int omp_get_num_threads() { return 1; }
inline int omp_get_thread_num() { return 0; }

#endif
