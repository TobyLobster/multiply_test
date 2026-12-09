"""Regenerates the tables in README.md from the ';!' headers and the results files.

Only the text between '<!-- BEGIN:name -->' and '<!-- END:name -->' marker lines is
replaced; everything else in README.md is written by hand.
"""
import re
import sys

from . import build, config, methods, spec as specs
from .cli import all_names, natural

README = config.ROOT / "README.md"


class Routine:
    def __init__(self, name):
        self.name = name
        self.spec = specs.load(config.TESTS / f"{name}.a")
        self.results = build.read_results(name)
        self.link = f"[{name}.a](tests/{name}.a)"

    @property
    def group(self):
        """Which set of tables the routine belongs in."""
        if self.name.startswith("smult"):
            return "signed"
        if self.name.startswith("omult"):
            return "misc"
        return "unsigned"

    @property
    def cycles(self):
        return float(self.results["AverageCycles"]) if self.results else None

    @property
    def bytes(self):
        return int(self.results["bytes"]) if self.results else None

    def beaten_by(self, routines):
        """A note naming the routines that do the same job in fewer cycles and fewer bytes."""
        if not self.results or not self.spec.job:
            return ""
        better = [r.name for r in routines if r is not self and r.results and r.spec.job == self.spec.job
                  and r.cycles < self.cycles and r.bytes < self.bytes]
        if not better:
            return ""
        better.sort(key=natural)
        names = better[0] if len(better) == 1 else ", ".join(better[:-1]) + " and " + better[-1]
        return f"({names} {'is' if len(better) == 1 else 'are'} faster and smaller)"

    def notes(self):
        notes = self.spec.notes
        init = int(self.results.get("InitBytes", 0)) if self.results else 0
        if init:
            extra = f"(memory includes {init} bytes of one-time init code)"
            tables = int(self.results.get("TableBytes", 0))
            if tables:
                extra = f"(memory includes {init} bytes of one-time init code and the {tables} bytes of tables it builds)"
            notes = f"{notes} {extra}" if notes else extra
        return notes


def table(header, alignment, rows):
    """Format a markdown table with padded columns. alignment: 'l', 'r' or 'c' per column."""
    widths = [max(len(row[i]) for row in [header] + rows) for i in range(len(header))]
    rules = {"l": lambda w: ":" + "-" * (w - 1), "r": lambda w: "-" * (w - 1) + ":", "c": lambda w: ":" + "-" * (w - 2) + ":"}
    lines = ["| " + " | ".join(cell.ljust(width) for cell, width in zip(header, widths)) + " |",
             "| " + " | ".join(rules[a](max(width, 3)) for a, width in zip(alignment, widths)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(cell.ljust(width) for cell, width in zip(row, widths)) + " |")
    return lines


def implementations(routines):
    rows = [[r.link, r.spec.op_text, methods.markdown(r.spec.method), r.spec.source] for r in routines]
    return table(["Source code", "Bits", "Method", "From"], "lccl", rows)


def results_rows(routines, medals, compare=False):
    rows = []
    tested = [r for r in routines if r.results]
    # Medals go to the fastest and the smallest of each bit size, where there is more than one
    # routine of that size to compare. In a table of mixed sizes the medal names the size.
    sizes = {}
    for r in tested:
        sizes.setdefault(r.spec.kind, []).append(r)
    mixed = len(sizes) > 1
    best = {kind: (min(r.cycles for r in group), min(r.bytes for r in group))
            for kind, group in sizes.items() if medals and kind and len(group) > 1}
    for r in routines:
        if r.results:
            fastest, smallest = best.get(r.spec.kind, (None, None))
            size = f" {r.spec.x_bits}x{r.spec.y_bits}={r.spec.out_bits}" if mixed else ""
            awards = [word + size for word, won in (("fastest", r.cycles == fastest), ("smallest", r.bytes == smallest)) if won]
            notes = r.notes()
            if compare:
                notes = " ".join(filter(None, [notes, r.beaten_by(routines)]))
            if awards:
                notes = f":1st_place_medal: {' and '.join(awards)}" + (f". {notes}" if notes else "")
            rows.append([r.link, r.results["AverageCycles"], r.results["MinCycles"], r.results["MaxCycles"],
                         r.results["bytes"], r.results.get("ZeroPage", "?"), notes])
        else:
            rows.append([r.link, "-", "-", "-", "-", "-", ("*no test results* " + r.notes()).strip()])
    return table(["Source code", "Average cycles", "Min", "Max", "Memory (bytes)", "Zero page (bytes)", "Notes"], "lrrrrrl", rows)


def results(routines, medals=False, compare=False):
    """The results table sorted by speed, with collapsed copies sorted by memory and by name.
    With medals, the fastest and the smallest routines are marked."""
    worst = float("inf")
    by_cycles = sorted(routines, key=lambda r: (r.cycles if r.results else worst, r.bytes or 0, natural(r.name)))
    by_memory = sorted(routines, key=lambda r: (r.bytes if r.results else worst, r.cycles or 0, natural(r.name)))
    by_name = sorted(routines, key=lambda r: natural(r.name))

    if len(routines) < 2:
        return results_rows(by_cycles, medals, compare)     # nothing to sort
    lines = ["Sorted by average cycles (fastest first):", ""]
    lines += results_rows(by_cycles, medals, compare)
    for summary, ordered in (("The same table sorted by memory (smallest first)", by_memory),
                             ("The same table sorted by name", by_name)):
        lines += ["", "<details>", f"<summary>{summary}</summary>", ""]
        lines += results_rows(ordered, medals, compare)
        lines += ["", "</details>"]
    return lines


def sections():
    """The content of every generated section, by marker name."""
    routines = [Routine(name) for name in all_names()]
    group = lambda g: [r for r in routines if r.group == g]
    kind = lambda k: [r for r in group("unsigned") if r.spec.kind == k]
    signed = lambda k: [r for r in group("signed") if r.spec.kind == k]
    signed_other = [r for r in group("signed") if r.spec.kind not in ("signed 8x8=16", "signed 16x16=32")]
    return {
        "implementations-unsigned": implementations(group("unsigned")),
        "implementations-signed":   implementations(group("signed")),
        "implementations-misc":     implementations(group("misc")),
        "results-8x8":              results(kind("unsigned 8x8=16"), medals=True),
        "results-16x16":            results(kind("unsigned 16x16=32"), medals=True),
        "results-signed-8x8":       results(signed("signed 8x8=16"), medals=True, compare=True),
        "results-signed-16x16":     results(signed("signed 16x16=32"), medals=True, compare=True),
        "results-signed-other":     results(signed_other, medals=True, compare=True),
        "results-misc":             results(group("misc"), compare=True),
    }


def regenerate(text):
    for name, lines in sections().items():
        pattern = re.compile(rf"(<!-- BEGIN:{name} -->\n).*?(<!-- END:{name} -->)", re.DOTALL)
        if not pattern.search(text):
            sys.exit(f"mt readme: README.md has no '<!-- BEGIN:{name} -->' ... '<!-- END:{name} -->' markers")
        body = "<!-- Generated by './mt readme' - do not edit by hand -->\n" + "\n".join(lines) + "\n"
        text = pattern.sub(lambda m: m.group(1) + body + m.group(2), text)
    return text


def main(check=False):
    old = README.read_text(encoding="utf-8")
    new = regenerate(old)
    if new == old:
        print("README.md is up to date")
        return 0
    if check:
        print("README.md is out of date: run './mt readme'")
        return 1
    README.write_text(new, encoding="utf-8")
    print("README.md tables updated")
    return 0
