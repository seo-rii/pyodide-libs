const exportsByModule = {
  "blas": [
    "ctrsm",
    "dtrsm",
    "strsm",
    "ztrsm"
  ],
  "lapack": [
    "cgees",
    "cgeev",
    "cgehrd",
    "cgeqp3",
    "cgeqrf",
    "cgesdd",
    "cgesvd",
    "cgetrf",
    "cgtsv",
    "cheevd",
    "chetrd",
    "cpotrf",
    "cungqr",
    "cunmqr",
    "dgees",
    "dgeev",
    "dgehrd",
    "dgeqp3",
    "dgeqrf",
    "dgesdd",
    "dgesvd",
    "dgetrf",
    "dgtsv",
    "dorgqr",
    "dormqr",
    "dpotrf",
    "dsyevd",
    "dsytrd",
    "sgees",
    "sgeev",
    "sgehrd",
    "sgeqp3",
    "sgeqrf",
    "sgesdd",
    "sgesvd",
    "sgetrf",
    "sgtsv",
    "sorgqr",
    "sormqr",
    "spotrf",
    "ssyevd",
    "ssytrd",
    "zgees",
    "zgeev",
    "zgehrd",
    "zgeqp3",
    "zgeqrf",
    "zgesdd",
    "zgesvd",
    "zgetrf",
    "zgtsv",
    "zheevd",
    "zhetrd",
    "zpotrf",
    "zungqr",
    "zunmqr"
  ]
};

// This shim is diagnostic only. The actual port adapts the prototype inside
// JAX's LAPACK implementation at build time, without modifying SciPy exports.
const inspectCapsules = `
import ctypes, json, sys
sys.path.insert(0, '/tmp/forge-jax')
from scipy.linalg import cython_blas, cython_lapack
capsule_tables = {'blas': cython_blas.__pyx_capi__, 'lapack': cython_lapack.__pyx_capi__}
get_name = ctypes.pythonapi.PyCapsule_GetName
get_name.argtypes = (ctypes.py_object,)
get_name.restype = ctypes.c_void_p
get_pointer = ctypes.pythonapi.PyCapsule_GetPointer
get_pointer.argtypes = (ctypes.py_object, ctypes.c_void_p)
get_pointer.restype = ctypes.c_void_p
create_capsule = ctypes.pythonapi.PyCapsule_New
create_capsule.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
create_capsule.restype = ctypes.py_object

def inspect_registered_capsules(names):
    result = {'blas': {}, 'lapack': {}}
    for module, keys in names.items():
        for name in keys:
            cap = capsule_tables[module][name]
            address = get_name(cap)
            result[module][name] = [get_pointer(cap, address), ctypes.string_at(address).decode()]
    return json.dumps(result)
`;

const initializeJax = `
def register_and_restore(replacements):
    from jaxlib.cpu import _lapack
    saved = {}
    try:
        for module, pointers in replacements.items():
            original = capsule_tables[module]
            for name, pointer in pointers.items():
                cap = original[name]
                saved[module, name] = cap
                original[name] = create_capsule(pointer, get_name(cap), None)
        _lapack.initialize()
    finally:
        for (module, name), cap in saved.items():
            capsule_tables[module][name] = cap
`;

function u32(value) {
  const bytes = [];
  do {
    const b = value & 0x7f;
    value >>>= 7;
    bytes.push(b | (value ? 0x80 : 0));
  } while (value);
  return bytes;
}
const section = (id, data) => [id, ...u32(data.length), ...data];
const string = (value) => [value.length, ...new TextEncoder().encode(value)];

function wrapF2cExport(target, arity) {
  // The imported target has result type i32 and only pointer parameters
  // (i32 on wasm32). The exported function has the same parameters and
  // result void. Its only behavior is forward all arguments, then drop i32.
  const i32 = 0x7f;
  const type = (results) => [0x60, ...u32(arity), ...Array(arity).fill(i32), ...results];
  const code = [0];
  for (let arg = 0; arg < arity; ++arg) code.push(0x20, ...u32(arg));
  code.push(0x10, 0, 0x1a, 0x0b); // call imported function, drop, end
  const bytes = new Uint8Array([
    0, 0x61, 0x73, 0x6d, 1, 0, 0, 0,
    ...section(1, [2, ...type([1, i32]), ...type([0])]),
    ...section(2, [1, ...string("shim"), ...string("target"), 0, 0]),
    ...section(3, [1, 1]),
    ...section(7, [1, ...string("forward"), 0, 1]),
    ...section(10, [1, ...u32(code.length), ...code]),
  ]);
  return new WebAssembly.Instance(new WebAssembly.Module(bytes), { shim: { target } }).exports.forward;
}

function pointerArity(signature) {
  if (!signature.startsWith("int (") || !signature.endsWith(")")) {
    throw new Error(`Not an f2c subroutine signature: ${signature}`);
  }
  const params = [];
  let depth = 0;
  let param = "";
  for (const chr of signature.slice(5, -1)) {
    if (chr === "," && depth === 0) {
      params.push(param);
      param = "";
    } else {
      if (chr === "(") ++depth;
      if (chr === ")") --depth;
      param += chr;
    }
  }
  params.push(param);
  if (depth || params.some((p) => !p.trimEnd().endsWith("*") && !p.includes("(*)"))) {
    throw new Error(`Unexpected nonpointer argument: ${signature}`);
  }
  return params.length;
}

export async function installF2cForwarders(pyodide) {
  pyodide.runPython(inspectCapsules);
  const names = JSON.stringify(JSON.stringify(exportsByModule));
  const capsules = JSON.parse(pyodide.runPython(`inspect_registered_capsules(json.loads(${names}))`));
  const { wasmTable, addFunction } = pyodide._module;
  const replacements = { blas: {}, lapack: {} };
  const receipt = { int: [], void: [] };
  for (const [module, entries] of Object.entries(capsules)) {
    for (const [name, [pointer, signature]] of Object.entries(entries)) {
      if (signature.startsWith("void (")) {
        receipt.void.push(name);
        continue;
      }
      const arity = pointerArity(signature);
      const target = wasmTable.get(pointer);
      if (typeof target !== "function") throw new Error(`Missing function for ${name}`);
      const wrapper = wrapF2cExport(target, arity);
      replacements[module][name] = addFunction(wrapper);
      receipt.int.push([name, arity]);
    }
  }
  if (receipt.int.length + receipt.void.length !== 60 || !replacements.lapack.sgetrf) {
    throw new Error("Unexpected Pyodide SciPy capsule ABI");
  }
  pyodide.runPython(initializeJax);
  const encoded = JSON.stringify(JSON.stringify(replacements));
  pyodide.runPython(`register_and_restore(json.loads(${encoded}))`);
  return receipt;
}
