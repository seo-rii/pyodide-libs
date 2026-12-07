#!/usr/bin/env python3
"""Download and verify the original Forge and Pyodide diagnostic inputs."""

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath


PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
FORGE = "https://repo.prefix.dev/emscripten-forge-bot/emscripten-forge-6x/"
WASM_IDLE_COMMIT = "80f1700a1c250c3408726d1dff801f68ad214517"
RUNTIME = {
    "pyodide.mjs": "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
    "python_stdlib.zip": "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    "pyodide.asm.mjs": "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    "pyodide.asm.wasm": "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
}
OPT_EINSUM = (
    "opt_einsum-3.4.0-py3-none-any.whl",
    "https://files.pythonhosted.org/packages/23/cd/066e86230ae37ed0be70aae89aabf03ca8d9f39c8aea0dec8029455b5540/opt_einsum-3.4.0-py3-none-any.whl",
    "69bb92469f86a1565195ece4ac0323943e83477171b91d24c35afe028a90d7cd",
)
FORGE_PACKAGES = (
    (
        "noarch/jax-0.11.2.dev20260824-pyh45a7026_1.tar.bz2",
        "49de2257d699c20c9c152c3d528bdb6535fdf649b05fb86e67f42dd776e61daf",
    ),
    (
        "emscripten-wasm32/jaxlib-0.11.2.dev20260824-py314ha620b51_1.tar.bz2",
        "be7ed6ae2656aba831899f02f7a53303ecffb8f30efb3244e7ab85efa63e9431",
    ),
)


def verify(data, sha, label):
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha:
        raise ValueError(f"{label}: expected SHA-256 {sha}, received {digest}")
    return data


def download(url, sha, label):
    # The public Forge service redirects to a signed download. Do not log query strings.
    data = subprocess.check_output(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "120", url]
    )
    return verify(data, sha, label)


def runtime_file(name, sha, wasm_idle):
    if wasm_idle is None:
        return download(PYODIDE + name, sha, name)
    compressed = name.startswith("pyodide.asm.")
    git_name = name + (".gz" if compressed else "")
    data = subprocess.check_output(
        ["git", "-C", str(wasm_idle), "show", f"{WASM_IDLE_COMMIT}:static/pyodide/{git_name}"]
    )
    return verify(gzip.decompress(data) if compressed else data, sha, name)


def make_forge_fixture(path):
    partial = path.with_suffix(".partial")
    try:
        with zipfile.ZipFile(
            partial, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=1
        ) as result:
            names = set()
            for name, sha in FORGE_PACKAGES:
                data = download(FORGE + name, sha, name)
                # ZIP is only transport into a throwaway worker. The original
                # .dist-info/WHEEL and compiled extension bytes are unchanged.
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:bz2") as original:
                    for member in original:
                        if not member.isfile() or "site-packages/" not in member.name:
                            continue
                        relative = PurePosixPath(member.name.split("site-packages/", 1)[1])
                        if relative.is_absolute() or ".." in relative.parts:
                            raise ValueError(f"Unexpected archive member: {member.name}")
                        if relative.suffix == ".pyc":
                            continue
                        key = relative.as_posix()
                        if key in names:
                            raise ValueError(f"Unexpected duplicate archive member: {key}")
                        names.add(key)
                        result.writestr(key, original.extractfile(member).read())
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / ".fixture")
    parser.add_argument("--wasm-idle", type=Path, help="Use a local checkout with the pinned runtime commit")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as jobs:
        files = {
            name: jobs.submit(runtime_file, name, sha, args.wasm_idle)
            for name, sha in RUNTIME.items()
        }
        for name, result in files.items():
            (args.output / name).write_bytes(result.result())
        lock = json.loads((args.output / "pyodide-lock.json").read_bytes())["packages"]
        wheels = [
            (lock[key]["file_name"], PYODIDE + lock[key]["file_name"], lock[key]["sha256"])
            for key in ("numpy", "scipy", "ml-dtypes")
        ] + [OPT_EINSUM]
        files = {name: jobs.submit(download, url, sha, name) for name, url, sha in wheels}
        for name, result in files.items():
            (args.output / name).write_bytes(result.result())
    make_forge_fixture(args.output / "forge-source-files.zip")
    (args.output / "wheel-list.json").write_text(json.dumps([name for name, _, _ in wheels]) + "\n")
    print(f"Verified Pyodide and Forge fixture: {args.output}")


if __name__ == "__main__":
    main()
