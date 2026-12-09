"""Paths and settings. Each can be overridden with an environment variable."""
import os
from pathlib import Path

ROOT    = Path(__file__).resolve().parent.parent
TESTS   = ROOT / "tests"
RESULTS = ROOT / "results"
BUILD   = ROOT / "build"
SOURCE  = ROOT / "source"

# The Z header library (https://github.com/redcode/Z), needed by the 6502 emulator.
Z_API   = Path(os.environ.get("MT_Z_API", ROOT.parent / "Z" / "API"))
ACME    = os.environ.get("MT_ACME", "acme")
CC      = os.environ.get("CC", "clang")
THREADS = int(os.environ.get("MT_THREADS", os.cpu_count() or 4))

LOAD_ADDRESS = 0x200


def check_dependencies():
    """Return a list of problems that would stop tests from building."""
    import shutil
    problems = []
    if not shutil.which(ACME):
        problems.append(f"the acme assembler ('{ACME}') was not found on the PATH (set MT_ACME)")
    if not shutil.which(CC):
        problems.append(f"the C compiler ('{CC}') was not found on the PATH (set CC)")
    if not (Z_API / "Z").is_dir():
        problems.append(f"the Z headers were not found at {Z_API} (clone https://github.com/redcode/Z "
                        "beside this folder, or set MT_Z_API to its API folder)")
    for name in ("6502.c", "6502.h"):
        if not (SOURCE / name).is_file():
            problems.append(f"source/{name} is missing (copy it from https://github.com/redcode/6502)")
    return problems
