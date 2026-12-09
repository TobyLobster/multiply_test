"""Draws the memory vs speed graphs, and the error maps for the approximate routines."""
import sys
from dataclasses import dataclass

from . import build, config, spec as specs
from .cli import all_names

# Where to put a routine's label relative to its point, where the default would overlap
LABEL_OFFSETS = {
    "mult2": (-33, -3), "mult85": (-40, -3), "mult20": (-40, -3), "mult24": (-40, -3),
    "mult40": (-40, -3), "mult51": (-40, -3), "mult57": (-40, -3), "mult60": (-40, -3),
    "mult8": (5, 4), "mult9": (5, 1), "mult34": (5, 1),
    "mult11": (5, -6), "mult26": (5, -6), "mult17": (5, -8),
    "mult30": (5, -1), "mult37": (5, -1),
}
DEFAULT_OFFSET = (5, -3)

KIND_8BIT  = "unsigned 8x8=16"
KIND_16BIT = "unsigned 16x16=32"


@dataclass
class Diagram:
    title: str
    filename: str
    xlimit: list
    ylimit: list
    kind: str
    method: str = ""        # if set, only routines using this method


DIAGRAMS = [
    Diagram("6502 unsigned multiply (8x8=16 bit), Memory vs speed", "6502_8x8=16_all", [0, 2100], [0, 2000], KIND_8BIT),
    Diagram("Multiply by repeated addition (8x8=16 bit), Memory vs speed", "6502_8x8=16_repeated_addition", [0, 50], [0, 5200], KIND_8BIT, "repeated addition"),
    Diagram("6502 unsigned multiply (8x8=16 bit), Memory vs speed", "6502_8x8=16", [0, 2200], [0, 175], KIND_8BIT),
    Diagram("6502 unsigned multiply (8x8=16 bit), Memory vs speed (detail)", "6502_8x8=16_detail", [0, 80], [0, 180], KIND_8BIT),
    Diagram("6502 unsigned multiply (16x16=32 bit), Memory vs speed", "6502_16x16=32", [0, 2300], [0, 760], KIND_16BIT),
    Diagram("6502 unsigned multiply (16x16=32 bit), Memory vs speed (detail)", "6502_16x16=32_detail", [0, 350], [0, 650], KIND_16BIT),
]

# (title, image in results/, output in results/)
ERROR_MAPS = [
    ("Errors in omult7.a (a log based approximation to X*Y/256)", "omult7.png", "log7.svg"),
    ("Errors in omult8.a (a log based approximation to X*Y/256)", "omult8.png", "log8.svg"),
    ("Errors in omult9.a (a log based approximation to X*Y/256) without +.5 bias", "omult9.png", "log9.svg"),
    ("Errors in omult9.a (a log based approximation to X*Y/256) with +.5 bias", "omult9_with_0.5_bias.png", "log9a.svg"),
    ("Errors in omult11.a (a table of squares based approximation to X*Y/256)", "omult11.png", "log11.svg"),
]


@dataclass
class Result:
    title: str
    bytes: int
    ave: float
    min: int
    max: int
    kind: str
    method: str


def load_results():
    """Results for every routine in the general 'mult' series that has passed its test."""
    results = []
    for name in all_names():
        if not name.startswith("mult"):
            continue
        data = build.read_results(name)
        if not data:
            continue
        spec = specs.load(config.TESTS / f"{name}.a")
        results.append(Result(name, int(data["bytes"]), float(data["AverageCycles"]),
                              int(data["MinCycles"]), int(data["MaxCycles"]), spec.kind, spec.method))
    return results


def is_good(result, others):
    """A routine is 'good' unless another one beats it on both memory and speed."""
    for other in others:
        if other is result:
            continue
        if ((result.bytes > other.bytes) and (result.ave >= other.ave)) or \
           ((result.bytes == other.bytes) and (result.ave > other.ave)):
            return False
    return True


def plot_diagram(plt, diagram, results):
    chosen = [r for r in results if r.kind == diagram.kind and (not diagram.method or r.method == diagram.method)]
    good = [r for r in chosen if is_good(r, chosen)]
    bad = [r for r in chosen if r not in good]

    fig, ax = plt.subplots(figsize=(10.5, 7))
    plt.xlim(diagram.xlimit)
    plt.ylim(diagram.ylimit)
    ax.minorticks_on()
    ax.set_xlabel("memory (bytes)")
    ax.set_ylabel("average time taken (cycles)")

    for group, colour in ((bad, "lightgrey"), (good, "orange")):
        x = [r.bytes for r in group]
        y = [r.ave for r in group]
        errors = [[r.ave - r.min for r in group], [r.max - r.ave for r in group]]
        ax.scatter(x, y, color=colour)
        ax.errorbar(x, y, yerr=errors, capsize=3, fmt="none", color=colour)

    for r in chosen:
        ax.annotate(r.title, xy=(r.bytes, r.ave), xytext=LABEL_OFFSETS.get(r.title, DEFAULT_OFFSET),
                    textcoords="offset points", color="black" if r in good else "lightgrey")

    plt.title(diagram.title)
    plt.savefig(config.RESULTS / f"{diagram.filename}.svg", metadata={"Date": None})
    plt.close(fig)
    return len(chosen)


def plot_error_map(plt, mpatches, title, image, output):
    path = config.RESULTS / image
    if not path.exists():
        print(f"  skipped {output}: results/{image} not found")
        return
    fig, ax = plt.subplots(figsize=(9, 7))
    plt.xlim([0, 256])
    plt.ylim([0, 256])
    ax.minorticks_on()
    ax.imshow(plt.imread(path), extent=[0, 256, 0, 256])
    ax.set_xticks([64, 128, 192, 256])
    ax.set_yticks([64, 128, 192, 256])
    ax.legend(handles=[mpatches.Patch(color="#ff0000", label="too small"),
                       mpatches.Patch(color="#00ff00", label="correct"),
                       mpatches.Patch(color="#0000ff", label="too large")],
              bbox_to_anchor=(1.05, 1), loc="upper left", borderaxespad=0.)
    ax.set_xlabel("input X")
    ax.set_ylabel("input Y")
    plt.title(title, pad=20)
    plt.savefig(config.RESULTS / output, metadata={"Date": None})
    plt.close(fig)


def main():
    try:
        import matplotlib as mpl
        mpl.use("Agg")
        import matplotlib.patches as mpatches
        import matplotlib.pyplot as plt
    except ImportError:
        sys.exit("mt plot: matplotlib is needed to draw the graphs. Install it with:\n"
                 "    python3 -m venv .venv && .venv/bin/pip install matplotlib\n"
                 "(mt uses the .venv folder automatically if it exists)")

    results = load_results()
    mpl.rcParams["svg.hashsalt"] = "hello!"
    for diagram in DIAGRAMS:
        count = plot_diagram(plt, diagram, results)
        print(f"  results/{diagram.filename}.svg ({count} routines)")
    mpl.rcParams["svg.hashsalt"] = "hello?"
    for title, image, output in ERROR_MAPS:
        plot_error_map(plt, mpatches, title, image, output)
        print(f"  results/{output}")
    return 0
