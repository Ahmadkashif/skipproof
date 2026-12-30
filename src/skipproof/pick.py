"""Order the tests of a change and fill a time budget."""

import json
import math
import zlib
from pathlib import Path

from .history import NAMES

DATA = Path(__file__).parent / "data"


def load(path=DATA / "model.json"):
    m = json.loads(Path(path).read_text())
    if tuple(m["names"]) != NAMES:
        raise ValueError("the stored weights don't match this version of the clues")
    return m


def chance(model, x):
    """How likely the test is to break, only good for comparing tests of one change."""
    z = model["start"] + sum(a * b for a, b in zip(model["weights"], x, strict=True))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def mix(text):
    return zlib.crc32(text.encode())


# Each rule gives a number to a test: (model, clues, seconds, a fixed shuffle). Highest first.
DEFAULT, LEARNED = "recently failed first", "learned"
RULES = {
    "recently failed first": lambda m, x, s, r: (x[0] + 1e-6) / s,  # tests that never failed follow, quickest first
    "learned": lambda m, x, s, r: chance(m, x) / math.sqrt(s),
    "shortest first": lambda m, x, s, r: 1 / s,
    "random": lambda m, x, s, r: r,
}


def fill(order, seconds, budget):
    """Take tests from the top, leaving out any that would go over the budget."""
    out, spent = [], 0.0
    for t in order:
        if spent + seconds[t] <= budget:
            out.append(t)
            spent += seconds[t]
    return out


def order(model, history, tests, files, rule=DEFAULT, seed=""):
    seconds, clues = history.seconds(tests), history.clues(tests, files)
    score = {t: RULES[rule](model, clues[t], seconds[t], mix(f"{seed}{t}")) for t in tests}
    return sorted(tests, key=lambda t: (-score[t], t)), seconds, clues


def pick(model, history, tests, files, share, rule=DEFAULT):
    """(tests still broken from last time, tests chosen within the share of time, tests to skip, clues, seconds).

    Broken tests run on top of the budget: their failure is no news, but someone is waiting for them to pass.
    """
    broken = [t for t in tests if history.broken(t)]
    rest = [t for t in tests if not history.broken(t)]
    ranked, seconds, clues = order(model, history, rest, files, rule)
    chosen = fill(ranked, seconds, share * sum(seconds.values()))
    taken = set(chosen)
    return broken, chosen, [t for t in ranked if t not in taken], clues, seconds | history.seconds(broken)
