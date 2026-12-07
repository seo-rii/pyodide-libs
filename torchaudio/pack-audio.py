#!/usr/bin/env python3
"""Package upstream TorchAudio Python and compiled Emscripten CPU libraries."""
from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
from subprocess import run
import hashlib
import json
import os
import sys

root = Path(sys.argv[1]).resolve()
commit = "455331b1b3bb4aabfe3228f6f911fc3f11ae93b1"
source = root / f"audio-{commit}"
version = "2.11.1+pyodide314.0.7.r1"
torch_version = "2.13.0+pyodide314.0.2.r7"
tag = "cp314-cp314-pyemscripten_2026_0_wasm32"
native_names = ("_torchaudio", "libtorchaudio")
dist = root / "wheel"
dist.mkdir(exist_ok=True)

with TemporaryDirectory(dir=root, prefix="audio-stage-") as work:
    stage = Path(work)
    package = stage / "torchaudio"
    copytree(source / "src/torchaudio", package)
    (package / "version.py").write_text(f"__version__ = {version!r}\ngit_version = {commit!r}\n")
    utils = package / "_extension/utils.py"
    old = '    suffix = ".pyd" if os.name == "nt" else ".so"\n'
    original = utils.read_text()
    if original.count(old) != 1:
        raise RuntimeError("Unexpected upstream native loader.")
    # Pyodide installs and dlopens every .so up front. Defer these genuine native
    # files until Torch is imported and its sibling libraries can be located.
    new = """    if sys.platform == "emscripten":
        path = _LIB_DIR / f"{lib}.wasm"
        if not path.is_file():
            return False
        torch_dir = Path(torch._C.__file__).parent
        variable = "LD_LIBRARY_PATH"
        previous = os.environ.get(variable)
        paths = [str(torch_dir), str(torch_dir.parent / "torch.libs")]
        if previous:
            paths.append(previous)
        os.environ[variable] = ":".join(paths)
        try:
            torch.ops.load_library(path)
        finally:
            if previous is None:
                os.environ.pop(variable, None)
            else:
                os.environ[variable] = previous
        return True
""" + old
    utils.write_text(original.replace("import os\n", "import os\nimport sys\n", 1).replace(old, new))
    (package / "lib").mkdir(exist_ok=True)
    for name in native_names:
        module = root / "build" / f"{name}.wasm"
        with module.open("rb") as stream:
            if stream.read(8) != b"\0asm\x01\0\0\0":
                raise RuntimeError(f"{module.name} is not a wasm32 side module.")
        copy2(module, package / "lib" / module.name)
    metadata = stage / f"torchaudio-{version}.dist-info"
    license_dir = metadata / "licenses"
    license_dir.mkdir(parents=True)
    copy2(source / "LICENSE", license_dir / "LICENSE")
    torch_license = Path(__file__).resolve().parent.parent / "torchvision/licenses/PyTorch-LICENSE"
    copy2(torch_license, license_dir / torch_license.name)
    (metadata / "METADATA").write_text("\n".join([
        "Metadata-Version: 2.4",
        "Name: torchaudio",
        f"Version: {version}",
        "Summary: TorchAudio CPU signal processing for Pyodide",
        "Requires-Python: >=3.14,<3.15",
        f"Requires-Dist: torch == {torch_version}",
        "License-Expression: BSD-2-Clause AND BSD-3-Clause",
        "Project-URL: Upstream, https://github.com/pytorch/audio/tree/v2.11.1",
        "License-File: LICENSE",
        f"License-File: {torch_license.name}",
        "",
        "TorchAudio CPU tensor build for CPython 3.14 / Emscripten 5.0.3.",
        "",
    ]))
    (metadata / "WHEEL").write_text(f"Wheel-Version: 1.0\nGenerator: pyodide-libs\nRoot-Is-Purelib: false\nTag: {tag}\n")
    run([sys.executable, "-m", "wheel", "pack", "-d", str(dist), str(stage)],
        env={**os.environ, "SOURCE_DATE_EPOCH": "1793232000"}, check=True)

wheel = dist / f"torchaudio-{version}-{tag}.whl"
print(json.dumps({"name": wheel.name, "size": wheel.stat().st_size, "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}))
