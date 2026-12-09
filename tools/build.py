"""Assembles a routine, builds its tester and runs it."""
import hashlib
import json
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from . import config, gen, spec as specs
from .spec import SpecError

SYMBOL_RE = re.compile(r"^\s*(\S+)\s*=\s*\$([0-9a-fA-F]+)")
TESTER_SOURCES = ("tester.c", "disassembler.c", "disassembler.h", "6502.c", "6502.h")
CFLAGS = ["-O3", "-Wno-unknown-warning-option", "-DCPU_6502_STATIC", "-DCPU_6502_USE_LOCAL_HEADER"]


INIT_TOOL_LOCK = threading.Lock()


class BuildError(Exception):
    pass


@dataclass
class Prepared:
    spec: specs.Spec
    folder: Path
    image: Path
    symbols: dict
    entry: int
    size: int
    init_bytes: int
    digest: str
    uses_png: bool
    init: int = None            # address of one-time set up code (';! init:'), if any
    table_bytes: int = 0        # bytes of tables built by the init code, outside the image


def run(command, **kwargs):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True, **kwargs)


def results_file(name):
    return config.RESULTS / "json" / f"results_{name}.json"


def read_results(name):
    """The 'results' dict from a results file, or None."""
    try:
        return json.loads(results_file(name).read_text())["results"]
    except (OSError, ValueError, KeyError):
        return None


def read_symbols(path):
    symbols = {}
    for line in Path(path).read_text().splitlines():
        m = SYMBOL_RE.match(line)
        if m:
            symbols[m.group(1)] = int(m.group(2), 16)
    return symbols


def assemble(source, folder):
    """Assemble a .a file. Returns (image path, symbols)."""
    folder.mkdir(parents=True, exist_ok=True)
    image = folder / "image.bin"
    symbol_file = folder / "symbols.txt"
    done = run([config.ACME, "-o", image, "-l", symbol_file, "-r", folder / "report.txt", source], cwd=config.ROOT)
    if done.returncode != 0:
        raise BuildError(f"acme failed:\n{(done.stdout + done.stderr).strip()}")
    return image, read_symbols(symbol_file)


def resolve_entry(spec, symbols, key="entry"):
    entry = getattr(spec, key)
    if entry.startswith("$") or entry[:2].lower() == "0x":
        return specs.parse_number(entry)
    if entry not in symbols:
        raise SpecError(f"{key} label '{entry}' is not defined in {spec.path.name} "
                        f"(add the label, or name the right one with ';! {key}:')")
    return symbols[entry]


def init_tool():
    """Build the program that runs a routine's one-time init code (source/init.c), once."""
    folder = config.BUILD / "obj"
    with INIT_TOOL_LOCK:
        objects = emulator_objects()
        source = config.SOURCE / "init.c"
        target = folder / "init"
        newest = max(source.stat().st_mtime, objects[0].stat().st_mtime)
        if not target.exists() or target.stat().st_mtime < newest:
            done = run([config.CC, *CFLAGS, f"-I{config.Z_API}", source, objects[0], "-o", target])
            if done.returncode != 0:
                raise BuildError(f"compiling init.c failed:\n{done.stderr.strip()}")
    return target


def run_init(prepared):
    """Run the init code, leaving the whole of memory afterwards in build/NAME/memory.bin."""
    memory = prepared.folder / "memory.bin"
    done = run([init_tool(), prepared.image, hex(config.LOAD_ADDRESS), hex(prepared.init), memory])
    if done.returncode != 0:
        raise BuildError(f"running the init code ('{prepared.spec.init}') failed:\n"
                         + (done.stdout + done.stderr).strip())
    prepared.table_bytes = int(re.search(r"table bytes = (\d+)", done.stdout).group(1))
    return memory


def emulator_objects():
    """Compile the parts of the tester that are the same for every test, once."""
    folder = config.BUILD / "obj"
    folder.mkdir(parents=True, exist_ok=True)
    objects = []
    for name in ("6502.c", "disassembler.c"):
        source = config.SOURCE / name
        target = folder / (source.stem + ".o")
        newest = max(p.stat().st_mtime for p in config.SOURCE.glob(source.stem + ".*"))
        if not target.exists() or target.stat().st_mtime < newest:
            done = run([config.CC, *CFLAGS, f"-I{config.Z_API}", "-c", source, "-o", target])
            if done.returncode != 0:
                raise BuildError(f"compiling {name} failed:\n{done.stderr.strip()}")
        objects.append(target)
    return objects


def png_flags():
    """Compiler flags for libpng (only needed by tests that draw an image)."""
    if shutil.which("pkg-config"):
        done = run(["pkg-config", "--cflags", "--libs", "libpng"])
        if done.returncode == 0:
            return done.stdout.split()
    return ["-lpng"]


def prepare(spec):
    """Assemble the routine and write its parameters.c. Cheap; no C compiling."""
    folder = config.BUILD / spec.name
    image, symbols = assemble(spec.path, folder)
    entry = resolve_entry(spec, symbols)
    size = image.stat().st_size
    if not config.LOAD_ADDRESS <= entry < config.LOAD_ADDRESS + size:
        raise SpecError(f"entry ${entry:04x} is outside the assembled code "
                        f"(${config.LOAD_ADDRESS:04x}-${config.LOAD_ADDRESS + size - 1:04x}); "
                        f"the source must start with '* = ${config.LOAD_ADDRESS:04x}'")

    init = None
    if spec.init:
        init = resolve_entry(spec, symbols, "init")
        if not config.LOAD_ADDRESS <= init < config.LOAD_ADDRESS + size:
            raise SpecError(f"init ${init:04x} is outside the assembled code")

    init_bytes = 0
    if "init_start" in symbols and "init_end" in symbols:
        init_bytes = symbols["init_end"] - symbols["init_start"]

    if spec.custom:
        parameters = spec.custom_file.read_text(encoding="utf-8", errors="replace")
    else:
        parameters = gen.generate(spec, symbols)
    target = folder / "parameters.c"
    if not target.exists() or target.read_text(encoding="utf-8", errors="replace") != parameters:
        target.write_text(parameters, encoding="utf-8")

    digest = hashlib.sha256()
    digest.update(image.read_bytes())
    digest.update(parameters.encode())
    digest.update(f"{entry} {spec.random} {init_bytes}".encode())
    for name in TESTER_SOURCES:
        digest.update((config.SOURCE / name).read_bytes())
    if init is not None:
        digest.update(f"init {init}".encode())
        digest.update((config.SOURCE / "init.c").read_bytes())

    return Prepared(spec, folder, image, symbols, entry, size, init_bytes, digest.hexdigest()[:16],
                    uses_png="write_image" in parameters, init=init)


def compile_tester(prepared):
    objects = emulator_objects()
    command = [config.CC, *CFLAGS, f"-I{prepared.folder}", f"-I{config.Z_API}",
               config.SOURCE / "tester.c", *objects, "-o", prepared.folder / "tester"]
    if prepared.uses_png:
        command += ["-DUSE_PNG", *png_flags()]
    done = run(command)
    if done.returncode != 0:
        errors = [line for line in done.stderr.splitlines() if "warning" not in line]
        raise BuildError("compiling the tester failed:\n" + "\n".join(errors[:30]))
    if prepared.init is not None:
        run_init(prepared)


def execute(prepared, random=None, threads=None):
    """Run the tester. Returns (passed, output text, results dict or None)."""
    spec = prepared.spec
    output = prepared.folder / "result.json"
    output.unlink(missing_ok=True)
    count = spec.random if random is None else random
    # With init code, the tester loads all of memory as the init code left it
    image, load = prepared.image, config.LOAD_ADDRESS
    if prepared.init is not None:
        image, load = prepared.folder / "memory.bin", 0
    command = [prepared.folder / "tester", "-t", spec.name, "-l", hex(load),
               "-e", hex(prepared.entry), "-n", threads or config.THREADS,
               "-i", image, "-o", output]
    if count:
        command += ["-r", count]
    done = run(command, cwd=config.ROOT)
    text = done.stdout + done.stderr
    if done.returncode != 0 or not output.exists():
        return False, text, None

    results = json.loads(output.read_text())["results"]
    # Tables built by the init code count towards the size, as they would if they were prebuilt
    results["bytes"] = str(prepared.size + prepared.table_bytes)
    results["InitBytes"] = str(prepared.init_bytes)
    if prepared.table_bytes:
        results["TableBytes"] = str(prepared.table_bytes)
    results["Hash"] = prepared.digest
    return True, text, results


def write_results(name, results):
    results_file(name).parent.mkdir(parents=True, exist_ok=True)
    results_file(name).write_text(json.dumps({"results": results}, indent=4) + "\n")
