#!/usr/bin/env python3
"""Stage exact Pyodide/Qiskit dependencies and a candidate Aer wheel."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
import subprocess
from urllib.parse import quote


CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
RUNTIME = {
    "pyodide.mjs": "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    "pyodide.asm.mjs": "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    "pyodide.asm.wasm": "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
    "python_stdlib.zip": "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def fetch(path, url, expected):
    if path.is_file() and digest(path) == expected:
        return
    temp = path.with_name(path.name + ".partial")
    try:
        subprocess.run(
            ["curl", "--retry", "2", "--fail", "--silent", "--show-error",
             "--location", "--max-time", "150", url, "-o", str(temp)],
            check=True,
        )
        if digest(temp) != expected:
            raise ValueError(f"unexpected SHA-256 for {path.name}")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def entry(name, version, filename, sha, imports, dependencies):
    return dict(
        name=name, version=version, file_name=filename, sha256=sha,
        imports=imports, depends=dependencies, install_dir="site", package_type="package",
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("qiskit_wheel", type=Path)
    parser.add_argument("aer_wheel", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    root = args.fixture.resolve()
    root.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, version, filename, checksum, imports, dependencies, wheel in (
        ("qiskit", "2.4.0", "qiskit-2.4.0-cp310-abi3-pyemscripten_2026_0_wasm32.whl",
         "c4b3f6f07a74421bfa07c44275cdfebfb2d2adf570433f43b80338e158b7275b",
         ["qiskit"], ["rustworkx", "numpy", "scipy", "dill", "stevedore", "typing-extensions"],
         args.qiskit_wheel),
        ("qiskit-aer", "0.18.4+pyodide314.0.7.r1",
         "qiskit_aer-0.18.4+pyodide314.0.7.r1-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
         digest(args.aer_wheel), ["qiskit_aer"],
         ["libopenblas", "qiskit", "numpy", "scipy", "python-dateutil"], args.aer_wheel),
    ):
        if wheel.name != filename or digest(wheel) != checksum:
            parser.error(f"unexpected wheel {wheel}")
        if wheel.resolve() != (root / filename).resolve():
            copyfile(wheel, root / filename)
        paths[name] = entry(name, version, filename, checksum, imports, dependencies)

    external = {
        "rustworkx": entry(
            "rustworkx", "0.18.1", "rustworkx-0.18.1-cp310-abi3-pyemscripten_2026_0_wasm32.whl",
            "67dcdfcc3dfc8262f7627d2b3ae85ac74de1b1dcababf637a1116444c4adb621",
            ["rustworkx"], ["numpy"],
        ),
        "dill": entry(
            "dill", "0.4.1", "dill-0.4.1-py3-none-any.whl",
            "1e1ce33e978ae97fcfcff5638477032b801c46c7c65cf717f95fbc2248f79a9d", ["dill"], [],
        ),
        "stevedore": entry(
            "stevedore", "5.10.0", "stevedore-5.10.0-py3-none-any.whl",
            "47c48dc09e75933106c1bba0a7690eef3b5acecdb807df6d47cc40b2532fa927", ["stevedore"], [],
        ),
    }

    def fetch_runtime(item):
        name, checksum = item
        fetch(root / name, CDN + quote(name), checksum)

    with ThreadPoolExecutor() as pool:
        list(pool.map(fetch_runtime, RUNTIME.items()))
    lock = json.loads((root / "pyodide-lock.json").read_text())
    packages = lock["packages"]
    packages.update(external)
    packages.update(paths)

    def get_package(name):
        item = packages[name]
        filename = item["file_name"]
        if Path(filename).name != filename:
            raise ValueError(f"invalid package filename {filename}")
        path = root / filename
        if path.is_file() and digest(path) == item["sha256"]:
            return
        if name in external:
            info = subprocess.check_output(
                ["curl", "-fsSL", "--max-time", "60",
                 f"https://pypi.org/pypi/{name}/{item['version']}/json"]
            )
            urls = json.loads(info)["urls"]
            url = next(url["url"] for url in urls if url["filename"] == filename)
        else:
            url = CDN + quote(filename)
        fetch(path, url, item["sha256"])

    seen = set()
    pending = ["qiskit-aer"]
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            pending.extend(packages[name]["depends"])
    with ThreadPoolExecutor() as pool:
        list(pool.map(get_package, sorted(seen)))
    (root / "pyodide-test-lock.json").write_text(json.dumps(lock))
    print(json.dumps(paths["qiskit-aer"]))


if __name__ == "__main__":
    main()
