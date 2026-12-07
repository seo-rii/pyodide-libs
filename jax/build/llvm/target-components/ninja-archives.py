"""Resolve target-only CMake static library dependencies without llvm-config."""
import re
import subprocess
import sys
from pathlib import Path

build = Path(sys.argv[1]).resolve()
archive = re.compile(r"\s+(?:\|\|? )?(lib/lib(?:LLVM|MLIR|lld)\w+\.a)\s*$")
seen = set()


def visit(target):
    if target in seen:
        return
    seen.add(target)
    result = subprocess.run(["ninja", "-C", str(build), "-t", "query", target],
                            check=True, capture_output=True, text=True).stdout
    inputs = result.split("\n  outputs:", 1)[0]
    file = build / target
    if not file.is_file():
        raise FileNotFoundError(file)
    print(file)
    for line in inputs.splitlines():
        match = archive.fullmatch(line)
        if match:
            visit(match[1])


for name in sys.argv[2:]:
    visit(f"lib/lib{name}.a")
