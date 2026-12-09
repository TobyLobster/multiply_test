"""Draws the memory vs speed graphs, and the error maps for the approximate routines."""
import math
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


# Places to try for a black label, nearest first: (x offset, y offset, horizontal alignment)
# in points. The routine's own LABEL_OFFSETS entry, if any, is tried before these.
def label_candidates():
    for d in (5, 9, 14, 20, 27, 35, 44, 54, 65, 77, 90, 104, 119, 135, 152, 170):
        # beside the dot first, then diagonals, then above and below, then the directions between
        for angle in (0, 180, 45, 315, 135, 225, 90, 270, 20, 340, 160, 200, 68, 292, 112, 248):
            x = d * math.cos(math.radians(angle))
            y = d * math.sin(math.radians(angle))
            if abs(x) < 0.3 * d:
                yield (0, round(y) + 2 if y > 0 else round(y) - 9, "center")
            else:
                # text is about 10 points tall, with its baseline at the offset
                yield (round(x), round(y) - 3 if y >= 0 else round(y) - 6, "left" if x > 0 else "right")


def overlaps(box, others):
    return any(box.x0 < o.x1 and o.x0 < box.x1 and box.y0 < o.y1 and o.y0 < box.y1 for o in others)


def place_labels(fig, ax, diagram, good):
    """Label the good routines in black, on top of everything else, moving each label to the
    nearest spot where it does not overlap another black label or cover another orange dot."""
    from matplotlib.transforms import Bbox

    renderer = fig.canvas.get_renderer()
    visible = [r for r in good if diagram.xlimit[0] <= r.bytes <= diagram.xlimit[1]
               and diagram.ylimit[0] <= r.ave <= diagram.ylimit[1]]
    axes_box = ax.get_window_extent(renderer)

    # The dots themselves are obstacles too (but a label may sit beside its own dot)
    dots = {}
    radius = 4 * fig.dpi / 72
    for r in visible:
        x, y = ax.transData.transform((r.bytes, r.ave))
        dots[r.title] = Bbox.from_extents(x - radius, y - radius, x + radius, y + radius)

    def leader_end(x, y, align):
        """Where a line from the dot meets a label at this offset (None if it is close enough)."""
        if max(abs(x), abs(y)) <= 16:
            return None
        return (x, y - 1 if y > 0 else y + 9) if align == "center" else (x - 1 if x > 0 else x + 1, y + 3)

    def leader_points(r, end):
        """Points along a leader line, in pixels."""
        if end is None:
            return []
        x0, y0 = ax.transData.transform((r.bytes, r.ave))
        x1, y1 = x0 + end[0] * fig.dpi / 72, y0 + end[1] * fig.dpi / 72
        return [(x0 + (x1 - x0) * i / 24, y0 + (y1 - y0) * i / 24) for i in range(4, 25)]

    def covers(box, points):
        return any(box.x0 < x < box.x1 and box.y0 < y < box.y1 for x, y in points)

    placed = []         # boxes of the black labels so far
    lines = []          # points along their leader lines
    for r in sorted(visible, key=lambda r: (r.bytes, r.ave, r.title)):
        candidates = list(label_candidates())
        if r.title in LABEL_OFFSETS:
            x, y = LABEL_OFFSETS[r.title]
            # (the entries that put a label to the left of its dot were tuned for the grey text)
            candidates.insert(0, (-5, y, "right") if x < 0 else (x, y, "left"))
        label = ax.annotate(r.title, xy=(r.bytes, r.ave), xytext=candidates[0][:2],
                            textcoords="offset points", color="black", zorder=5)
        obstacles = placed + [box for title, box in dots.items() if title != r.title]
        # First look for a place where the lines are clear of the labels too; failing that,
        # one where at least no two labels overlap.
        found = False
        for strict in (True, False):
            for x, y, align in candidates:
                label.set_position((x, y))
                label.set_ha(align)
                box = label.get_window_extent(renderer)
                inside = (box.x0 >= axes_box.x0 and box.x1 <= axes_box.x1 and
                          box.y0 >= axes_box.y0 and box.y1 <= axes_box.y1)
                line = leader_points(r, leader_end(x, y, align))
                clear = not strict or (not covers(box, lines) and not any(covers(other, line) for other in placed))
                if inside and clear and not overlaps(box, obstacles):
                    found = True
                    break
            if found:
                break
        if not found:
            print(f"  warning: no clear place found for the label of {r.title} in {diagram.filename}")
        # A label that had to move away from its dot gets a thin line back to it
        if line:
            ax.annotate("", xy=(r.bytes, r.ave), xytext=leader_end(x, y, align), textcoords="offset points",
                        arrowprops={"arrowstyle": "-", "color": "black", "linewidth": 0.5, "shrinkB": 4},
                        zorder=4)
        placed.append(box)
        lines += line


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

    # Grey labels go underneath, in their usual places. Black labels are drawn on top of them
    # (they may cover grey ones) and are placed so that no two black labels overlap.
    for r in bad:
        ax.annotate(r.title, xy=(r.bytes, r.ave), xytext=LABEL_OFFSETS.get(r.title, DEFAULT_OFFSET),
                    textcoords="offset points", color="lightgrey", zorder=3)
    place_labels(fig, ax, diagram, good)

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
