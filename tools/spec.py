"""Reads the machine readable ';!' header lines of a tests/NAME.a file.

    ;! op:     unsigned 16x16=32        what is computed: (unsigned|signed) AxB=C [>>N]
    ;! in:     x = $02,$03  y = A,X     where each operand goes, low byte first
    ;! out:    $06, $07, Y, A           where the result is found, low byte first
    ;! entry:  mult                     label (or $address) to call. Default: mult
    ;! poke:   $21=$04 X=2 C=1          constant set up before every call (optional)
    ;! init:   mult_init                label (or $address) of one-time set up code, called
                                        once before testing starts (optional)
    ;! random: 10000000                 test this many random inputs, not every input
    ;! check:  custom                   use the hand written tests/NAME.c instead of op/in/out
                                        ('op' may still be given, to say what is computed)
    ;! compare: no                      leave this routine out of the README's 'X is faster and
                                        smaller' notes (for routines that do more than 'op' says)
    ;! method: tables of squares        for the README (see tools/methods.py)
    ;! from:   Author (year)            for the README
    ;! notes:  free text                for the README results table
    ;! bits:   16x16=32                 for the README, if the text derived from 'op' won't do

A location is a register (A, X, Y), an address ($hex), or a label from the source with an
optional offset (e.g. 'loop+1', for routines whose inputs are written into the code).
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from .methods import METHODS

KEYS = ("op", "in", "out", "entry", "init", "poke", "random", "check", "compare", "method", "from", "notes", "bits")
REGISTERS = ("A", "X", "Y")
FLAGS = {"C": 0x01, "Z": 0x02, "I": 0x04, "D": 0x08, "V": 0x40, "N": 0x80}

OP_RE = re.compile(r"^(unsigned|signed)\s+(\d+)\s*x\s*(\d+)\s*=\s*(\d+)(?:\s*>>\s*(\d+))?$")
LOCATION_RE = re.compile(r"^(?:\$([0-9a-fA-F]+)|([A-Za-z_.][A-Za-z0-9_.]*)(?:\+(\d+))?)$")


class SpecError(Exception):
    pass


@dataclass
class Spec:
    name: str
    path: Path
    signed: bool = False
    x_bits: int = 0
    y_bits: int = 0
    out_bits: int = 0
    shift: int = 0
    x: list = field(default_factory=list)       # locations, low byte first
    y: list = field(default_factory=list)
    out: list = field(default_factory=list)
    pokes: list = field(default_factory=list)   # (location or flag or 'P', value)
    entry: str = "mult"
    init: str = ""                              # label or $address of one-time set up code
    random: int = 0
    custom: bool = False
    compare: bool = True                        # include in the README's comparison notes
    method: str = ""
    source: str = ""                            # the 'from' line
    notes: str = ""
    bits: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def custom_file(self):
        return self.path.with_suffix(".c")

    @property
    def op_text(self):
        """e.g. '16x16=32', as shown in the README."""
        if self.bits:
            return self.bits
        if not self.x_bits:
            return ""
        return f"{self.x_bits}x{self.y_bits}={self.out_bits}" + (" (*signed*)" if self.signed else "")

    @property
    def job(self):
        """What is computed, e.g. 'unsigned 16x16=16', for comparing routines that do the same
        thing. Unlike 'kind' this is also set for a custom check that has an 'op' line."""
        if not self.x_bits or not self.compare:
            return ""
        shift = f" >>{self.shift}" if self.shift else ""
        return f"{'signed' if self.signed else 'unsigned'} {self.x_bits}x{self.y_bits}={self.out_bits}{shift}"

    @property
    def kind(self):
        """'unsigned 8x8=16' etc. Used to group routines; empty for custom checks."""
        if self.custom or not self.x_bits:
            return ""
        shift = f" >>{self.shift}" if self.shift else ""
        return f"{'signed' if self.signed else 'unsigned'} {self.x_bits}x{self.y_bits}={self.out_bits}{shift}"


def parse_location(text):
    """'A' -> 'A'; '$12' -> 0x12; 'label+1' -> ('label', 1)"""
    if text.upper() in REGISTERS:
        return text.upper()
    m = LOCATION_RE.match(text)
    if not m:
        raise SpecError(f"'{text}' is not a register, $address or label")
    if m.group(1):
        return int(m.group(1), 16)
    return (m.group(2), int(m.group(3) or 0))


def parse_number(text):
    text = text.strip()
    try:
        if text.startswith("$"):
            return int(text[1:], 16)
        return int(text, 0)
    except ValueError:
        raise SpecError(f"'{text}' is not a number") from None


def parse_locations(text):
    return [parse_location(item) for item in re.split(r"[,\s]+", text.strip()) if item]


def read_header(path):
    """Return the ';!' lines of a file as a dict."""
    raw = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith(";!"):
            continue
        key, colon, value = line[2:].partition(":")
        key = key.strip().lower()
        if not colon or key not in KEYS:
            raise SpecError(f"unrecognised header line: {line.strip()}\n  valid keys: {', '.join(KEYS)}")
        if key in raw:
            raise SpecError(f"'{key}' appears more than once")
        raw[key] = value.strip()
    return raw


def load(path):
    path = Path(path)
    spec = Spec(name=path.stem, path=path)
    raw = spec.raw = read_header(path)
    if not raw:
        raise SpecError("no ';!' header lines found (see 'mt new' for a template)")

    spec.entry  = raw.get("entry", "mult")
    spec.init   = raw.get("init", "")
    spec.method = raw.get("method", "")
    spec.source = raw.get("from", "")
    spec.notes  = raw.get("notes", "")
    spec.bits   = raw.get("bits", "")
    if "random" in raw:
        spec.random = parse_number(raw["random"].replace(",", "").replace("_", ""))

    for name in filter(None, spec.method.split(" + ")):
        if name not in METHODS:
            raise SpecError(f"unknown method '{name}'. Valid methods: {', '.join(METHODS)}")

    for item in raw.get("poke", "").split():
        target, equals, value = item.partition("=")
        if not equals:
            raise SpecError(f"poke '{item}' should look like $21=$04, X=2 or C=1")
        value = parse_number(value)
        if target.upper() == "P" or (target.upper() in FLAGS and target.upper() not in REGISTERS):
            spec.pokes.append((target.upper(), value))
        else:
            spec.pokes.append((parse_location(target), value))

    compare = raw.get("compare", "yes").lower()
    if compare not in ("yes", "no"):
        raise SpecError("'compare' can only be 'yes' or 'no'")
    spec.compare = compare == "yes"

    check = raw.get("check", "")
    if check:
        if check != "custom":
            raise SpecError("'check' can only be 'custom'")
        spec.custom = True
        if not spec.custom_file.is_file():
            raise SpecError(f"'check: custom' needs a {spec.custom_file.name} file")
        for key in ("in", "out", "poke"):
            if key in raw:
                raise SpecError(f"'{key}' is not used with 'check: custom' (the .c file does that job)")
    else:
        for key in ("op", "in", "out"):
            if key not in raw:
                raise SpecError(f"missing ';! {key}:' line")

    if "op" in raw:
        m = OP_RE.match(raw["op"])
        if not m:
            raise SpecError(f"op '{raw['op']}' should look like 'unsigned 16x16=32' or 'signed 8x8=16', "
                            "optionally followed by '>>8'")
        spec.signed   = m.group(1) == "signed"
        spec.x_bits   = int(m.group(2))
        spec.y_bits   = int(m.group(3))
        spec.out_bits = int(m.group(4))
        spec.shift    = int(m.group(5) or 0)
    if spec.custom:
        return spec

    m = re.match(r"^x\s*=\s*(.*?)\s+y\s*=\s*(.*)$", raw["in"])
    if not m:
        raise SpecError(f"in '{raw['in']}' should look like 'x = $02,$03  y = $04,$05'")
    spec.x   = parse_locations(m.group(1))
    spec.y   = parse_locations(m.group(2))
    spec.out = parse_locations(raw["out"])

    for label, bits, locations in (("x", spec.x_bits, spec.x), ("y", spec.y_bits, spec.y), ("out", spec.out_bits, spec.out)):
        if not 1 <= bits <= 64:
            raise SpecError(f"{label} is {bits} bits wide, which is not supported")
        need = (bits + 7) // 8
        if len(locations) != need:
            raise SpecError(f"{label} is {bits} bits so needs {need} byte location(s), but {len(locations)} given")
    if spec.x_bits + spec.y_bits > 64:
        raise SpecError("the two inputs together must fit in 64 bits")
    if spec.x_bits + spec.y_bits > 34 and not spec.random:
        raise SpecError(f"{spec.x_bits + spec.y_bits} bits of input is too many to test exhaustively: "
                        "add a ';! random: N' line")
    return spec
