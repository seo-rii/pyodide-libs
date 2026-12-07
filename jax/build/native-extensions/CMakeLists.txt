cmake_minimum_required(VERSION 3.20)
project(jax_pyodide_native_probes LANGUAGES C CXX)
if(NOT EMSCRIPTEN OR NOT CMAKE_SIZEOF_VOID_P EQUAL 4)
  message(FATAL_ERROR "Select the wasm32 SDK using emcmake")
endif()
if(NOT DEFINED INPUTS)
  message(FATAL_ERROR "Set INPUTS to the verified source and header staging directory")
endif()
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_C_VISIBILITY_PRESET hidden)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
add_compile_options(-fwasm-exceptions -mno-tail-call -msimd128 -fno-strict-aliasing)
set(PYTHON_HEADERS "${INPUTS}/xbuildenv/pyodide-root/cpython/installs/python-3.14.2/include/python3.14")
set(NUMPY_HEADERS "${INPUTS}/numpy/numpy/_core/include")
set(JAX "${INPUTS}/source")
set(XLA "${INPUTS}/xla")
set(NB "${INPUTS}/nanobind")
set(ABSL_BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(ABSL_ENABLE_INSTALL OFF CACHE BOOL "" FORCE)
set(ABSL_PROPAGATE_CXX_STD ON CACHE BOOL "" FORCE)
add_subdirectory("${INPUTS}/abseil" abseil EXCLUDE_FROM_ALL)

function(configure_python_side_module name)
  target_include_directories(${name} PRIVATE "${PYTHON_HEADERS}")
  target_link_options(${name} PRIVATE -fwasm-exceptions -mno-tail-call
    -sSUPPORT_LONGJMP=wasm -sSIDE_MODULE=2
    "LINKER:-Bsymbolic" "LINKER:--export=PyInit_${name}")
  set_target_properties(${name} PROPERTIES SUFFIX ".so" RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/modules")
endfunction()

add_executable(cpu_feature_guard "${JAX}/jaxlib/cpu_feature_guard.c")
configure_python_side_module(cpu_feature_guard)

add_executable(_lapack
  "${JAX}/jaxlib/cpu/lapack.cc"
  "${JAX}/jaxlib/cpu/lapack_kernels.cc"
  "${JAX}/jaxlib/cpu/tridiagonal_solve_kernels.cc"
  "${NB}/src/nb_combined.cpp")
target_include_directories(_lapack PRIVATE "${JAX}"
  "${XLA}" "${XLA}/third_party/tsl"
  "${NB}/include" "${INPUTS}/robin-map/include"
  "${INPUTS}/eigen" "${NUMPY_HEADERS}")
# The hybrid test can load the Forge _jax module in the same process. Its
# different compiler ABI must not share nanobind's private C++ state.
target_compile_definitions(_lapack PRIVATE NB_DOMAIN=jax_pyodide_lapack NB_COMPACT_ASSERTIONS)
target_link_libraries(_lapack PRIVATE absl::statusor absl::synchronization)
configure_python_side_module(_lapack)

add_executable(_sparse
  "${JAX}/jaxlib/cpu/sparse.cc"
  "${JAX}/jaxlib/cpu/sparse_kernels.cc"
  "${NB}/src/nb_combined.cpp")
target_include_directories(_sparse PRIVATE "${JAX}"
  "${XLA}" "${XLA}/third_party/tsl"
  "${NB}/include" "${INPUTS}/robin-map/include"
  "${INPUTS}/eigen" "${NUMPY_HEADERS}")
target_compile_definitions(_sparse PRIVATE NB_DOMAIN=jax_pyodide_sparse NB_COMPACT_ASSERTIONS)
target_link_libraries(_sparse PRIVATE absl::base)
configure_python_side_module(_sparse)
