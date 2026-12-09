"""The 'mt' command: run, check and add 6502 multiply routine tests."""
import argparse
import fnmatch
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import build, config, spec as specs
from .build import BuildError
from .spec import SpecError


def natural(name):
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def all_names():
    return sorted((path.stem for path in config.TESTS.glob("*.a")), key=natural)


def select(patterns, everything):
    names = all_names()
    if everything or not patterns:
        return names
    chosen = []
    for pattern in patterns:
        pattern = pattern.removesuffix(".a").removeprefix("tests/")
        matches = [name for name in names if fnmatch.fnmatchcase(name, pattern)]
        if not matches:
            sys.exit(f"mt: no test matches '{pattern}' (tests are the .a files in tests/)")
        chosen += [name for name in matches if name not in chosen]
    return chosen


def need_dependencies():
    problems = config.check_dependencies()
    if problems:
        sys.exit("mt: cannot build the tests:\n  " + "\n  ".join(problems))


def prepare_one(name):
    """Returns (name, Prepared or None, error text or None)."""
    try:
        spec = specs.load(config.TESTS / f"{name}.a")
        return name, build.prepare(spec), None
    except (SpecError, BuildError) as error:
        return name, None, str(error)


def cmd_run(args):
    need_dependencies()
    if not args.names and not args.all and not args.changed:
        sys.exit("mt run: name the tests to run (e.g. 'mt run mult5 smult*'), or use --all or --changed")
    names = select(args.names, args.all)
    failed, passed, skipped = {}, [], []

    # Assemble everything and work out what needs running
    with ThreadPoolExecutor(args.jobs) as pool:
        prepared_list = list(pool.map(prepare_one, names))

    todo = []
    for name, prepared, error in prepared_list:
        if error:
            failed[name] = error
            build.results_file(name).unlink(missing_ok=True)
        elif args.changed and not args.quick and (build.read_results(name) or {}).get("Hash") == prepared.digest:
            skipped.append(name)
        else:
            todo.append(prepared)

    # Compile the testers in parallel
    def compile_one(prepared):
        try:
            build.compile_tester(prepared)
            return None
        except BuildError as error:
            return str(error)

    if todo:
        build.emulator_objects()
    with ThreadPoolExecutor(args.jobs) as pool:
        compile_errors = list(pool.map(compile_one, todo))

    # Run them one at a time (each run uses every core)
    for prepared, error in zip(todo, compile_errors):
        name = prepared.spec.name
        if error:
            failed[name] = error
            build.results_file(name).unlink(missing_ok=True)
            print(f"{name:<10} FAILED to build")
            continue
        started = time.time()
        ok, text, results = build.execute(prepared, random=args.quick, threads=args.threads)
        elapsed = time.time() - started
        if ok:
            if not args.quick:
                build.write_results(name, results)
            passed.append(name)
            init = f" (+{results['InitBytes']} init)" if results["InitBytes"] != "0" else ""
            bytes_text = f"{int(results['bytes']) - int(results['InitBytes'])}{init}"
            print(f"{name:<10} ok   cycles: avg {results['AverageCycles']:>9}  min {results['MinCycles']:>6}  "
                  f"max {results['MaxCycles']:>6}   bytes: {bytes_text:<16} "
                  f"{results['Mode']} {int(results['Inputs']):,} inputs, {elapsed:.1f}s", flush=True)
            if args.verbose:
                print(text)
        else:
            build.results_file(name).unlink(missing_ok=True)
            failed[name] = text
            print(f"{name:<10} FAILED", flush=True)

    if skipped:
        print(f"{len(skipped)} unchanged test(s) skipped")
    if args.quick and passed:
        print("(quick run: results files were not updated)")
    for name, text in failed.items():
        print(f"\n---- {name} failed ----")
        lines = text.rstrip().splitlines()
        print("\n".join(lines if args.verbose else lines[:60]))
        if not args.verbose and len(lines) > 60:
            print(f"... ({len(lines) - 60} more lines, use -v to see them all)")
    if failed:
        print(f"\n{len(passed)} passed, {len(failed)} FAILED: {' '.join(failed)}")
        return 1
    print(f"{len(passed)} passed")
    return 0


def cmd_check(args):
    need_dependencies()
    names = select(args.names, False)
    bad = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        for name, prepared, error in pool.map(prepare_one, names):
            if error:
                bad += 1
                print(f"{name:<10} ERROR: {error}")
            elif args.verbose:
                spec = prepared.spec
                print(f"{name:<10} entry ${prepared.entry:04x} ({spec.entry})  {prepared.size:>5} bytes"
                      f"  init {prepared.init_bytes:>3}  {'custom' if spec.custom else spec.kind}")
            if not error:
                spec = prepared.spec
                for key, label in (("method", "method"), ("from", "from")):
                    if key not in spec.raw:
                        print(f"{name:<10} warning: no ';! {label}:' line (used by the README tables)")
    print(f"{len(names) - bad} ok, {bad} with errors")
    return 1 if bad else 0


TEMPLATE = """; {name}.a
;
; Describe the routine here: where it came from, and what it does.
;
;! op:     unsigned 8x8=16
;! in:     x = A  y = X
;! out:    $02, A
;! entry:  mult
;! method: shift and add
;! from:   Author (year)
;! notes:

* = $0200

mult
    ; the routine goes here. It must end with an RTS.
    rts
"""


def cmd_new(args):
    path = config.TESTS / f"{args.name}.a"
    if path.exists():
        sys.exit(f"mt new: {path.relative_to(config.ROOT)} already exists")
    path.write_text(TEMPLATE.format(name=args.name))
    print(f"created {path.relative_to(config.ROOT)}\n"
          f"Edit it (the ';!' lines are described in tools/spec.py), then run: ./mt run {args.name}")
    return 0


def cmd_plot(args):
    from . import plot
    return plot.main()


def cmd_readme(args):
    from . import readme
    return readme.main(check=args.check)


OVERVIEW = """\
Test and compare 6502 multiply routines.

Each routine is one file, tests/NAME.a. Lines in it starting ';!' say how to
call the routine and what it should return; mt assembles it, runs it in a 6502
emulator over every possible input (or a random sample), checks each answer
and counts the cycles.

commands:
  run      assemble, test and time routines; write results/json/results_NAME.json
  check    check the ';!' headers and assemble, without running anything
  new      create a skeleton tests/NAME.a to fill in
  plot     draw the graphs (results/*.svg) from the results
  readme   regenerate the tables in README.md from the headers and results

Use 'mt COMMAND --help' for the options of one command."""

EXAMPLES = """\
examples:
  mt run mult5                 test one routine in full
  mt run mult5 'smult*'        several; patterns need quotes
  mt run --all --quick         quick sanity check of everything
  mt run --changed             re-test whatever has been edited since its results
  mt run omult3 -v             show the tester's full output
  mt check -v                  list every test with its entry address and size
  mt new mult99                start a new routine
  mt plot && mt readme         refresh the graphs and README tables

header lines in tests/NAME.a:
  ;! op:     unsigned 16x16=32     unsigned|signed AxB=C, optionally '>>N'
  ;! in:     x = $02,$03  y = A,X  where the inputs go, low byte first:
                                   A, X, Y, $address or label+offset
  ;! out:    $06, $07, Y, A        where the result is, low byte first
  ;! entry:  mult                  label or $address to call (default: mult)
  ;! poke:   $21=$02 X=2 C=1 D=0   optional values to set before each call
  ;! init:   mult_init             optional label or $address of set-up code,
                                   called once before testing starts
                                   (tables it builds count towards the size)
  ;! random: 10000000              test this many random inputs, not all of them
  ;! check:  custom                use tests/NAME.c to check instead of op/in/out
  ;! compare: no                   leave out of the README's 'X is faster and smaller' notes
  ;! method: tables of squares     README 'Method' column (list: tools/methods.py)
  ;! from:   Author (year)         README 'From' column; markdown allowed
  ;! bits:   ...                   optional override for the README 'Bits' column
  ;! notes:  ...                   README results notes
  Labels init_start and init_end around one-time setup code report its size
  separately as InitBytes.

environment variables:
  MT_Z_API      folder of the Z headers (default: ../Z/API)
  MT_ACME       the ACME assembler (default: acme)
  CC            the C compiler (default: clang)
  MT_THREADS    threads to use (default: the number of CPU cores)

files:
  tests/NAME.a                     the routine and its ';!' header
  tests/NAME.c                     hand-written checker, for 'check: custom'
  build/NAME/                      assembled image, symbols, generated checker
  results/json/results_NAME.json   cycles and bytes for each routine
  results/*.svg                    graphs drawn by 'mt plot'

exit status: 0 if everything passed, 1 if any test failed or had an error."""

RUN_HELP = """\
Assemble, test and time routines.

Each test is run over every possible input, unless its header has a 'random:'
line, and every answer is checked. A test that passes writes
results/json/results_NAME.json. A test that fails (wrong answer, does not
return, does not assemble) has its results file deleted and its first failure
shown with a trace; the remaining tests still run.

Tests run one at a time, each using every core. An 8 bit test takes a second
or so; a 16x16 bit test runs 2^32 inputs and can take 15 minutes or more."""

RUN_EXAMPLES = """\
examples:
  mt run mult5                 one test
  mt run mult1 mult2 'omult*'  several; patterns (* ? [..]) need quotes
  mt run --all                 everything (hours)
  mt run --changed             only tests edited since their results were written
  mt run --all --quick         1,000,000 random inputs each; results not updated
  mt run mult1 --quick 50000   a smaller sample
  mt run smult3 -v             show the tester's full output"""

CHECK_HELP = """\
Check the ';!' header of each test (all of them if none are named), assemble
it and resolve its entry label. Nothing is emulated, so this takes seconds.
Also warns about missing 'method:' and 'from:' lines, which the README tables
use."""

NEW_HELP = """\
Create tests/NAME.a with a placeholder header and routine. Edit it, then run
'mt run NAME'. No other file needs changing: tests are found by scanning
tests/, and the graphs and README tables are built from the headers."""

PLOT_HELP = """\
Draw the graphs in results/ (*.svg) from results/json. Which graph a routine
appears on comes from its 'op:' and 'method:' header lines. Needs matplotlib;
mt uses .venv/bin/python automatically if that exists."""

README_HELP = """\
Rewrite the tables in README.md between the '<!-- BEGIN:name -->' and
'<!-- END:name -->' markers, from the test headers and results/json. Text
outside the markers is left alone."""


def main(argv=None):
    raw = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(prog="mt", usage="mt COMMAND [options]", description=OVERVIEW,
                                     epilog=EXAMPLES, formatter_class=raw)
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", help=argparse.SUPPRESS)

    p = sub.add_parser("run", help="assemble, test and time routines", description=RUN_HELP,
                       epilog=RUN_EXAMPLES, formatter_class=raw)
    p.add_argument("names", nargs="*", metavar="NAME",
                   help="test names or patterns, e.g. mult5 'smult*' (tests/ and .a are optional)")
    p.add_argument("--all", action="store_true", help="run every test in tests/")
    p.add_argument("--changed", action="store_true",
                   help="only run tests whose routine, checker or the tester itself has changed since "
                        "their results were written (or that have no results)")
    p.add_argument("--quick", type=int, nargs="?", const=1000000, metavar="N",
                   help="sanity check: test N random inputs (default 1,000,000) rather than the full run. "
                        "Results files are not updated")
    p.add_argument("-j", "--jobs", type=int, default=config.THREADS, metavar="N",
                   help=f"assemble and compile N tests at once (default {config.THREADS})")
    p.add_argument("-n", "--threads", type=int, metavar="N",
                   help=f"threads used to run each test (default {config.THREADS})")
    p.add_argument("-v", "--verbose", action="store_true",
                   help="show the tester's full output, and all of a failure rather than its first 60 lines")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("check", help="check headers and assemble, without running anything",
                       description=CHECK_HELP, formatter_class=raw)
    p.add_argument("names", nargs="*", metavar="NAME", help="test names or patterns (default: every test)")
    p.add_argument("-j", "--jobs", type=int, default=config.THREADS, metavar="N",
                   help=f"assemble N tests at once (default {config.THREADS})")
    p.add_argument("-v", "--verbose", action="store_true",
                   help="list every test: entry address, size, init bytes and what it computes")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("new", help="create a skeleton tests/NAME.a", description=NEW_HELP, formatter_class=raw)
    p.add_argument("name", metavar="NAME", help="name of the new test, e.g. mult99")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("plot", help="draw the graphs in results/ from the results",
                       description=PLOT_HELP, formatter_class=raw)
    p.set_defaults(func=cmd_plot)

    p = sub.add_parser("readme", help="regenerate the tables in README.md",
                       description=README_HELP, formatter_class=raw)
    p.add_argument("--check", action="store_true",
                   help="change nothing; report whether README.md is up to date (exit status 1 if not)")
    p.set_defaults(func=cmd_readme)

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    return args.func(args)
