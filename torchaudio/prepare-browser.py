#!/usr/bin/env python3
"""Stage hash-pinned Pyodide, Torch and a TorchAudio wheel for a local browser test."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

cdn = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
runtime = {
    "pyodide.mjs": "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    "pyodide.asm.mjs": "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    "pyodide.asm.wasm": "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
    "python_stdlib.zip": "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
torch_release = "https://github.com/mmtftr/pyodide-pytorch/releases/download/torch-2.13.0-pyodide-314.0.2-r7/"
filelock_release = "https://files.pythonhosted.org/packages/28/00/db89d339bc4ecdc8087fa7b8607ba22ffc27bf96286f340c9620bea428b3/"
audio_version = "2.11.1+pyodide314.0.7.r1"
torch_version = "2.13.0+pyodide314.0.2.r7"
tag = "cp314-cp314-pyemscripten_2026_0_wasm32"

wheel_path = Path(sys.argv[1]).resolve()
public = Path(sys.argv[2]).resolve()
public.mkdir(exist_ok=True, parents=True)

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def fetch(name, url, expected):
    if Path(name).name != name:
        raise ValueError(f"Invalid package filename: {name!r}")
    final = public / name
    if final.is_file() and digest(final) == expected:
        return
    temp = public / (name + ".partial")
    try:
        subprocess.run(["curl", "--retry", "2", "--fail", "--silent", "--show-error", "--location", url, "-o", str(temp)], check=True)
        if digest(temp) != expected:
            raise RuntimeError(f"SHA-256 mismatch: {name}")
        temp.replace(final)
    finally:
        temp.unlink(missing_ok=True)

for name, sha in runtime.items():
    fetch(name, cdn + quote(name), sha)
lock = json.loads((public / "pyodide-lock.json").read_text())
packages = lock["packages"]

def entry(name, version, filename, sha, dependencies=()):
    return dict(name=name, version=version, file_name=filename, sha256=sha,
                imports=[name], depends=list(dependencies), install_dir="site", package_type="package")

external = {
    "torch": (torch_release, entry("torch", torch_version, f"torch-{torch_version}-{tag}.whl",
              "074e99919ddc271a0e955c90dac57a0aab5569db5bcf3ae0941b75e11b8a5e69",
              ("filelock", "typing-extensions", "setuptools", "sympy", "networkx", "jinja2", "fsspec", "numpy"))),
    "filelock": (filelock_release, entry("filelock", "4.2.1", "filelock-4.2.1-py3-none-any.whl",
                 "7be2662e9e826b9bba28afc0f843a123280d799a2ea44bb5d35ccec67905ae44")),
}
for name, (_, item) in external.items():
    packages[name] = item
visited = set()
def dependency(name):
    if name in visited:
        return
    visited.add(name)
    item = packages[name]
    for child in item["depends"]:
        dependency(child)
    filename = item["file_name"]
    index = external[name][0] if name in external else cdn
    fetch(filename, index + quote(filename), item["sha256"])

dependency("torch")
assert wheel_path.name == f"torchaudio-{audio_version}-{tag}.whl", wheel_path.name
sha = digest(wheel_path)
final = public / wheel_path.name
if final != wheel_path:
    same = final.is_file() and digest(final) == sha
    if not same:
        temporary = final.with_suffix(".partial")
        temporary.write_bytes(wheel_path.read_bytes())
        temporary.replace(final)
packages["torchaudio"] = entry("torchaudio", audio_version, wheel_path.name, sha, ("torch",))
(public / "pyodide-test-lock.json").write_text(json.dumps(lock))
print(json.dumps({"wheel": wheel_path.name, "sha256": sha, "dependencies": sorted(visited)}))
