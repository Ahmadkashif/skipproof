"""Pick which tests to run for a change, and measure how many new failures the choice would have missed."""

import argparse
import csv
import sys
import time

from . import __version__, backtest, pick
from .history import NAMES, History

LEAST = 10
RECENT = 20


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skipproof", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("demo", help="show the recorded test results and pick tests for a made-up change, offline")
    p.add_argument("--out", default="demo/index.html")
    for name, text in (("backtest", "replay your past builds and show what each budget would have missed"), ("pick", "pick tests for the change you have now")):
        p = sub.add_parser(name, help=text)
        p.add_argument("runs", help="CSV, oldest build first: build, test, seconds, failed (0 or 1)")
        p.add_argument("changes", help="CSV: build, file")
    p.add_argument("--changed", nargs="*", default=[], metavar="FILE", help="files in the change")
    p.add_argument("--share", type=float, default=0.2, help="share of the full test time to spend")
    p.add_argument("--rule", choices=list(pick.RULES), default=pick.DEFAULT, help="how to rank the tests; only 'learned' looks at the changed files")
    p.add_argument("--why", action="store_true", help="print the reasons on standard error")
    p = sub.add_parser("bench", help="repeat the RTPTorrent test, needs numpy")
    p.add_argument("folder", help="the folder with the CSV files, plain or as .csv.gz")
    p.add_argument("--out", default="data/model")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            from . import demo

            start = time.time()
            print(demo.run(args.out))
            print(f"wrote {args.out} in {time.time() - start:.1f}s")
        elif args.command == "backtest":
            print(report(read(args.runs, args.changes)))
        elif args.command == "pick":
            choose(args)
        else:
            from .rtptorrent import run

            run(args.folder, args.out)
            print(f"wrote {args.out}")
    except ImportError as e:
        print(f"skipproof: this command needs numpy ({e}). Run it with uv, which installs it", file=sys.stderr)
        return 2
    except (ValueError, OSError) as e:
        print(f"skipproof: {e}", file=sys.stderr)
        return 2
    return 0


def rows(path, columns):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        lost = [c for c in columns if c not in (r.fieldnames or [])]
        if lost:
            raise ValueError(f"{path} needs the columns {', '.join(lost)}")
        yield from r


def read(runs, changes):
    """[(changed files, {test: (seconds, failed)})], in the order builds first appear in the runs file."""
    builds = {}
    for n, r in enumerate(rows(runs, ("build", "test", "seconds", "failed")), 1):
        try:
            seconds = float(r["seconds"])
        except (TypeError, ValueError):
            raise ValueError(f"{runs} record {n}: seconds must be a number") from None
        if r["failed"] not in ("0", "1") or not 0 <= seconds < float("inf"):
            raise ValueError(f"{runs} record {n}: failed must be 0 or 1, and seconds can't be negative")
        found = builds.setdefault(r["build"], ([], {}))[1]
        a = found.get(r["test"], (0.0, False))
        found[r["test"]] = max(a[0], seconds), a[1] or r["failed"] == "1"
    for r in rows(changes, ("build", "file")):
        if r["build"] in builds:
            builds[r["build"]][0].append(r["file"])
    if not builds:
        raise ValueError(f"{runs} has no builds")
    return list(builds.values())


def report(builds):
    got = backtest.replay(pick.load(), builds, len(builds))
    if len(got) < LEAST:
        raise ValueError(f"only {len(got)} builds broke a passing test after the first {backtest.WARM_UP:.0%} of the history. At least {LEAST} are needed to measure misses")
    out = [f"{len(builds):,} builds, {len(got):,} of them broke a passing test after the warm-up.", "",
           "Share of those builds where the picked tests would have shown it:", f"{'share of test time':<24}" + "".join(f"{s:>6.0%}" for s in backtest.SHARES)]  # fmt: skip
    table = {r: backtest.caught(got, r) for r in pick.RULES}
    out += [f"{r:<24}" + "".join(f"{v:>6.0%}" for v in table[r]) for r in table]
    i, rule = backtest.SHARES.index(0.2), pick.DEFAULT
    low, high = backtest.lead({"here": got}, rule)
    if low > 0:
        rule = pick.LEARNED
    out += ["", f'Use --rule "{rule}" here. At 20% of the time it would have missed {1 - table[rule][i]:.0%} of them until the next full run.',
            f'The learned rule\'s lead over "{pick.DEFAULT}" is {low * 100:+.0f} to {high * 100:+.0f} points (95% interval).']  # fmt: skip
    return "\n".join(out)


def choose(args):
    if not 0 < args.share <= 1:
        raise ValueError("--share must be above 0 and at most 1")
    builds, h = read(args.runs, args.changes), History()
    for files, results in builds:
        h.add(files, results)
    tests = sorted({t for _, results in builds[-RECENT:] for t in results})
    model = pick.load()
    broken, chosen, skipped, clues, seconds = pick.pick(model, h, tests, args.changed, args.share, args.rule)
    for t in broken + chosen:
        print(t)
        if args.why:
            print(f"  {t}: {'failed last time' if t in broken else reason(clues[t])}", file=sys.stderr)
    time = sum(seconds.values())
    print(f"{len(broken)} still broken, {len(chosen)} picked, {len(skipped)} skipped: {sum(seconds[t] for t in broken + chosen):.0f} of {time:.0f} seconds. Run the skipped ones later, for example every night.", file=sys.stderr)


def reason(x):
    """The plainest fact behind a test's place."""
    clue = dict(zip(NAMES, x, strict=True))
    if clue["new"]:
        return "new test"
    if clue["own_file"]:
        return "its own file changed"
    if clue["lately"] > 0.01:
        return "failed lately"
    if clue["together"] > 0:
        return "broke before when these files changed"
    return "quick to run"
