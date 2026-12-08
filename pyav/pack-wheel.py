"""Insert the namespaced FFmpeg side module and its license into PyAV's wheel."""

from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


def main():
    wheel, ffmpeg, source, output = map(lambda arg: Path(arg).resolve(), sys.argv[1:])
    if not wheel.name.endswith("-cp314-cp314-pyemscripten_2026_0_wasm32.whl"):
        raise ValueError(f"Unexpected PyAV wheel tag: {wheel.name}")
    if not ffmpeg.read_bytes().startswith(b"\x00asm\x01\x00\x00\x00"):
        raise ValueError("Expected a WebAssembly FFmpeg side module")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        staging = Path(directory)
        subprocess.run(
            [sys.executable, "-m", "wheel", "unpack", "--dest", staging, wheel],
            check=True,
        )
        package, = staging.iterdir()
        shutil.copyfile(ffmpeg, package / "av" / "libpyav_ffmpeg.wasm")
        info, = package.glob("*.dist-info")
        licenses = info / "licenses"
        licenses.mkdir(exist_ok=True)
        with tarfile.open(source, "r:xz") as archive:
            license_file = archive.extractfile("ffmpeg-8.1.4/COPYING.LGPLv2.1")
            if license_file is None:
                raise ValueError("FFmpeg archive lacks its corresponding license")
            (licenses / "FFmpeg-COPYING.LGPLv2.1").write_bytes(license_file.read())
        metadata = info / "METADATA"
        text = metadata.read_text()
        original = "License-Expression: BSD-3-Clause\n"
        if text.count(original) != 1:
            raise ValueError("Expected upstream PyAV BSD license metadata")
        text = text.replace(
            original,
            "License-Expression: BSD-3-Clause AND LGPL-2.1-or-later\n"
            "License-File: FFmpeg-COPYING.LGPLv2.1\n"
            "Project-URL: FFmpeg source, https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz\n",
        )
        metadata.write_text(text)
        subprocess.run(
            [sys.executable, "-m", "wheel", "pack", "--dest-dir", output, package],
            check=True,
        )

    shutil.copyfile(source, output / source.name)
    files = [output / wheel.name, output / source.name]
    checksums = "".join(f"{sha256(file.read_bytes()).hexdigest()}  {file.name}\n" for file in files)
    (output / "SHA256SUMS").write_text(checksums)
    print(checksums, end="")


if __name__ == "__main__":
    main()
