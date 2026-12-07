#!/usr/bin/env python3
"""Check JAX wheel identity, tags, records and Wasm file shapes before a browser test."""

import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile


TAGS = {"jax": "py3-none-any", "jaxlib": "cp314-cp314-pyemscripten_2026_0_wasm32"}
WASM = b"\0asm\x01\0\0\0"
JAXLIB_EXTENSIONS = {
    f"jaxlib/{module}.jax-ext.wasm"
    for module in (
        "_jax", "_xla", "_hlo", "_ifrt_proxy", "cpu_feature_guard",
        "cpu/_lapack", "cpu/_sparse", "utils", "weakref_lru_cache",
        "_pretty_printer", "_profiler", "_profile_data",
        "mlir/_mlir_libs/_mlir", "mlir/_mlir_libs/_jax_mlir_ext",
        "mlir/_mlir_libs/_chlo", "mlir/_mlir_libs/_stablehlo",
        "mlir/_mlir_libs/_sdy", "mlir/_mlir_libs/_sdyMpmd", "mlir/_mlir_libs/_mlirHlo",
    )
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalized(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def file_digest(stream, algorithm):
    h = hashlib.new(algorithm)
    length = 0
    while chunk := stream.read(1 << 20):
        h.update(chunk)
        length += len(chunk)
    return h, length


def audit(path, distribution):
    path = Path(path)
    tag = TAGS[distribution]
    require(path.name.startswith(distribution + "-") and path.name.endswith(f"-{tag}.whl"),
            f"Wrong filename tag for {distribution}: expected {tag}")
    version = path.name[len(distribution) + 1 : -len(f"-{tag}.whl")]
    require(bool(version), "Missing wheel version")
    with zipfile.ZipFile(path) as wheel:
        files = {}
        for info in wheel.infolist():
            name = info.filename
            parts = PurePosixPath(name).parts
            require(not name.startswith("/") and ".." not in parts and "\\" not in name,
                    f"Unsafe member: {name}")
            require(not stat.S_ISLNK(info.external_attr >> 16), f"Symlink member: {name}")
            if info.is_dir():
                continue
            require(name not in files, f"Duplicate member: {name}")
            files[name] = info

        manifest = f"{distribution}-{version}.dist-info/"
        require({name.split('/', 1)[0] for name in files if '.dist-info/' in name}
                == {manifest[:-1]}, "Unexpected wheel metadata directory")
        headers = BytesParser().parsebytes(wheel.read(manifest + "WHEEL"))
        require(headers.get_all("Tag") == [tag], "Internal wheel tag differs from filename")
        require(headers["Root-Is-Purelib"] == ("true" if distribution == "jax" else "false"),
                "Unexpected Root-Is-Purelib for the distribution")
        metadata = BytesParser().parsebytes(wheel.read(manifest + "METADATA"))
        require(normalized(metadata["Name"]) == distribution and metadata["Version"] == version,
                "Wheel metadata identity differs from filename")

        record_path = manifest + "RECORD"
        rows = list(csv.reader(io.StringIO(wheel.read(record_path).decode("utf-8"))))
        require(all(len(row) == 3 for row in rows), "Malformed RECORD row")
        require(len(rows) == len(files) and {row[0] for row in rows} == set(files),
                "RECORD does not name every file exactly once")
        for name, digest, size in rows:
            if name == record_path:
                require(not digest and not size, "RECORD listed its own digest")
                continue
            algorithm, separator, expected = digest.partition("=")
            require(separator and algorithm in ("sha256", "sha384", "sha512"),
                    f"Missing or unsupported hash for {name}")
            with wheel.open(files[name]) as f:
                actual, count = file_digest(f, algorithm)
            actual = base64.urlsafe_b64encode(actual.digest()).rstrip(b"=").decode()
            require(actual == expected and str(count) == size, f"Corrupt RECORD entry: {name}")

        binaries = sorted(name for name in files if name.endswith((".so", ".wasm", ".pyd", ".dll", ".dylib")))
        if distribution == "jaxlib":
            missing = JAXLIB_EXTENSIONS.difference(binaries)
            require(not missing, f"Missing deferred native extensions: {', '.join(sorted(missing))}")
            require(not any(name.endswith(".so") for name in binaries),
                    "Pyodide must not eagerly load a jaxlib side module during installation")
            for name in binaries:
                with wheel.open(files[name]) as f:
                    require(f.read(len(WASM)) == WASM, f"Not a WebAssembly v1 module: {name}")
        else:
            require(not binaries, "The pure JAX wheel contains a native binary")
    with path.open("rb") as f:
        h, size = file_digest(f, "sha256")
    return {"name": distribution, "version": version, "file_name": path.name,
            "sha256": h.hexdigest(), "bytes": size, "tag": tag, "wasmModules": binaries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jax_wheel")
    parser.add_argument("jaxlib_wheel", nargs="?")
    args = parser.parse_args()
    wheels = [audit(args.jax_wheel, "jax")]
    if args.jaxlib_wheel:
        wheels.append(audit(args.jaxlib_wheel, "jaxlib"))
        require(wheels[0]["version"] == wheels[1]["version"], "JAX and jaxlib must be a matched pair")
    print(json.dumps(wheels))


if __name__ == "__main__":
    main()
