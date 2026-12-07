from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
from subprocess import run
import hashlib
import json
import os
import sys

root = Path(__file__).resolve().parent
source = root / 'vision-0.28.0'
version = '0.28.0+pyodide314.0.7.r1'
torch_version = '2.13.0+pyodide314.0.2.r7'
tag = 'cp314-cp314-pyemscripten_2026_0_wasm32'
wheel_name = f'torchvision-{version}-{tag}.whl'
dist = root / 'wheel'
dist.mkdir(exist_ok=True)

with TemporaryDirectory(dir=root, prefix='vision-stage-') as work:
    stage = Path(work)
    package = stage / 'torchvision'
    copytree(source / 'torchvision', package, ignore=lambda d, names: {'csrc'} & set(names))
    (package / 'version.py').write_text(f"__version__ = {version!r}\ngit_version = '8fb87713a24951e639c494b0f2a8a81b5f8e33a6'\n")
    original = (source/'torchvision'/'extension.py').read_text()
    replacement = '''        if sys.platform == "emscripten":
            package_dir = os.path.dirname(__file__)
            torch_dir = os.path.dirname(torch._C.__file__)
            torch_libs = os.path.join(os.path.dirname(torch_dir), "torch.libs")
            lib_path = os.path.join(package_dir, f"_vision_{lib_name}.wasm")
            variable = "LD_LIBRARY_PATH"
            previous = os.environ.get(variable)
            paths = [torch_dir, torch_libs]
            if previous:
                paths.append(previous)
            os.environ[variable] = ":".join(paths)
            try:
                torch.ops.load_library(lib_path)
            finally:
                if previous is None:
                    os.environ.pop(variable, None)
                else:
                    os.environ[variable] = previous
        else:
            lib_path = _get_extension_path(lib_name)
            torch.ops.load_library(lib_path)
'''
    original_block = '        lib_path = _get_extension_path(lib_name)\n        torch.ops.load_library(lib_path)\n'
    assert original.count(original_block) == 1
    updated = original.replace(original_block,replacement).replace('import os\n','import os\nimport sys\n',1)
    # Retain real native modules; the .wasm suffix defers dlopen until TorchVision
    # can temporarily point the WebAssembly dynamic linker at both Torch paths.
    (package / 'extension.py').write_text(updated)
    copy2(root/'build'/'ops'/'_C.so',package/'_vision__C.wasm')
    copy2(root/'build'/'image'/'image.so',package/'_vision_image.wasm')
    metadata = stage / f'torchvision-{version}.dist-info'
    licenses = metadata / 'licenses'
    licenses.mkdir(parents=True)
    copy2(source/'LICENSE',licenses/'torchvision-LICENSE')
    eport_root = root/'em-cache'/'ports'
    licenses_for = {
        'giflib-COPYING': source/'torchvision/csrc/io/image/cpu/giflib/README',
        'libwebp-COPYING': root/'libwebp-1.6.0/COPYING',
        'libwebp-PATENTS': root/'libwebp-1.6.0/PATENTS',
        'libpng-LICENSE': eport_root/'libpng/libpng-1.6.55/LICENSE',
        'libjpeg-README': eport_root/'libjpeg/jpeg-9f/README',
        'zlib-README': next((eport_root/'zlib').glob('zlib-*/README')),
    }
    for filename,path in licenses_for.items():
        copy2(path, licenses/filename)
    (metadata/'METADATA').write_text('\n'.join([
        'Metadata-Version: 2.4',
        'Name: torchvision',
        f'Version: {version}',
        'Summary: TorchVision 0.28 CPU operators and image codecs for Pyodide',
        'Requires-Python: >=3.14,<3.15',
        f'Requires-Dist: torch == {torch_version}',
        'Requires-Dist: numpy',
        'Requires-Dist: pillow != 8.3.*, >= 5.3.0',
        'License-Expression: BSD-3-Clause',
        'Project-URL: Upstream, https://github.com/pytorch/vision/tree/v0.28.0',
        'License-File: licenses/torchvision-LICENSE',
        '',
        'TorchVision CPU build for CPython 3.14 / Emscripten 5.0.3.',
        '',
    ]))
    (metadata/'WHEEL').write_text(f'Wheel-Version: 1.0\nGenerator: trinity Pyodide build\nRoot-Is-Purelib: false\nTag: {tag}\n')
    run([sys.executable,'-m','wheel','pack','-d',str(dist),str(stage)],env={**os.environ,'SOURCE_DATE_EPOCH':'1783718400'},check=True)

wheel=dist/wheel_name
print(json.dumps({'name':wheel.name,'size':wheel.stat().st_size,'sha256':hashlib.sha256(wheel.read_bytes()).hexdigest()}))
