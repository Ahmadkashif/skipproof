"""Replay past builds: had we run only the picked tests, which new failures would we have missed?"""

import random

from . import pick
from .history import History

SHARES = (0.05, 0.1, 0.2, 0.3, 0.5, 0.75)
WARM_UP = 0.3


def replay(model, builds, total, warm_up=WARM_UP, watch=None):
    """One row for each build with a new failure after the warm-up.

    `first` is true when none of the newly failing tests had ever failed before. A row holds, for every rule and share of test time, whether at least one new failure would have been seen.
    `spent` is the real share of the build's test time, with the tests still broken from last time on top.
    Every build is added to the history in full, as if the skipped tests ran later, say every night.
    """
    h, rows = History(), []
    for n, (files, results) in enumerate(builds):
        if n >= warm_up * total and (fresh := h.new_failures(results)):
            rest = [t for t in results if not h.broken(t)]
            row = {"build": n, "files": len(files), "tests": len(results), "new": len(fresh), "first": not any(t in h.tests and h.tests[t].failed for t in fresh), "caught": {}, "share": {}, "spent": {}}
            whole = sum(s for s, _ in results.values()) or 1.0
            again = sum(s for t, (s, _) in results.items() if h.broken(t))
            for rule in pick.RULES:
                ranked, seconds, clues = pick.order(model, h, rest, files, rule, seed=n)
                time = sum(seconds.values())
                plans = [pick.fill(ranked, seconds, s * time) for s in SHARES]
                got = [fresh.intersection(p) for p in plans]
                row["caught"][rule] = [bool(g) for g in got]
                row["spent"][rule] = [(again + sum(results[t][0] for t in p)) / whole for p in plans]
                row["share"][rule] = [len(g) / len(fresh) for g in got]
            if watch:
                watch(clues, seconds, fresh)
            rows.append(row)
        h.add(files, results)
    return rows


def caught(rows, rule, key="caught"):
    """Share of builds with a new failure where the picked tests show one, for each share of test time."""
    return [sum(r[key][rule][i] for r in rows) / len(rows) for i in range(len(SHARES))]


def lead(by_project, rule, share=0.2, rounds=1000, seed=3):
    """95% interval of the learned rule's lead over another, resampling projects and then the builds inside them."""
    rng, i, out = random.Random(seed), SHARES.index(share), []
    gaps = [[r["caught"][pick.LEARNED][i] - r["caught"][rule][i] for r in rows] for rows in by_project.values()]
    for _ in range(rounds):
        means = [sum(rng.choices(g, k=len(g))) / len(g) for g in rng.choices(gaps, k=len(gaps))]
        out.append(sum(means) / len(means))
    out.sort()
    return [out[int(0.025 * rounds)], out[int(0.975 * rounds)]]
