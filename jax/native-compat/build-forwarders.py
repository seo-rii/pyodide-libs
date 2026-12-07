#!/usr/bin/env python3
"""Build test-only Wasm f2c forwarders without Pyodide JS table APIs."""

import argparse
import json
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent


def emit_forwarders(routines):
    lines = [
        ".text", ".tabletype __indirect_function_table, funcref",
        ".globaltype __memory_base, i32, immutable",
        ".hidden jax_f2c_targets",
    ]
    exports = ["jax_f2c_set_target"]
    for slot, (_, name, arity) in enumerate(routines):
        if not re.fullmatch(r"[a-z][a-z0-9_]+", name) or not 1 <= arity <= 24:
            raise ValueError(f"Invalid Wasm forwarder specification: {name}, {arity}")
        symbol = f"jax_f2c_{name}"
        if symbol in exports:
            raise ValueError(f"Repeated routine: {name}")
        exports.append(symbol)
        arguments = ", ".join(["i32"] * arity)
        # This is an explicitly typed Wasm call. No cast between different
        # C++ function pointer types or JavaScript numeric stand-in is used.
        lines += [
            f'.section .text.{symbol},"",@',
            f".globl {symbol}",
            f".type {symbol},@function",
            f"{symbol}:",
            f".functype {symbol} ({arguments}) -> ()",
            *(f"local.get {i}" for i in range(arity)),
            "global.get __memory_base",
            "i32.const jax_f2c_targets@MBREL",
            "i32.add",
            f"i32.load {slot * 4}",
            f"call_indirect __indirect_function_table, ({arguments}) -> (i32)",
            "drop",
            "end_function",
        ]
    return "\n".join(lines) + "\n", exports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new output directory")
    args = parser.parse_args()
    version = subprocess.check_output(["emcc", "--version"], text=True)
    if not re.search(r"\s5\.0\.3(?:-git)?(?:\s|$)", version):
        parser.error("Use the official Emscripten 5.0.3 SDK")
    routines = json.loads((HERE / "routines.json").read_text())
    if len(routines) != 60:
        raise ValueError("Expected the 60 Forge JAX SciPy routines")
    source, exports = emit_forwarders(routines)
    args.output.mkdir()
    assembly = args.output / "forwarders.s"
    assembly.write_text(source)
    subprocess.run(
        [
            "emcc", "-O2", "-m32", "-fPIC", "-sSIDE_MODULE=2",
            str(assembly), str(HERE / "targets.c"),
            *(f"-Wl,--export={name}" for name in exports),
            "-o", str(args.output / "jax-f2c.so"),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
