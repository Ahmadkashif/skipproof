"""What past builds say about each test. Only builds already added are ever used."""

import re
from collections import defaultdict

NAMES = ("lately", "rate", "near", "own_file", "words", "folder", "together", "new")
FADE = 0.8
MOST_FILES = 300
PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
PLAIN = {"test", "tests", "it", "impl", "java", "src", "main", "org", "com", "spec"}


def words(name):
    return frozenset(w.lower() for w in PART.findall(name)) - PLAIN


def split_test(name):
    """(folder, last name) of 'org.shop.CartTest' or 'tests/shop/test_cart.py'."""
    if "/" in name:
        folder, _, last = name.partition("::")[0].rpartition("/")
        return folder, last.rpartition(".")[0] or last
    folder, _, last = name.split("$")[0].rpartition(".")
    return folder.replace(".", "/"), last


def split_file(path):
    folder, _, last = path.rpartition("/")
    return folder, last.partition(".")[0] or last


class Past:
    """One test so far."""

    __slots__ = ("lately", "failed", "runs", "broken", "last_fail", "seconds")

    def __init__(self, seconds):
        self.lately, self.failed, self.runs, self.broken, self.last_fail, self.seconds = 0.0, 0, 0, False, None, seconds


class History:
    def __init__(self):
        self.tests = {}
        self.builds = 0
        self.together = defaultdict(lambda: defaultdict(int))  # file: {test: new failures when the file changed}
        self.changed = defaultdict(int)
        self.parts = {}

    def split(self, test):
        if test not in self.parts:
            folder, last = split_test(test)
            self.parts[test] = folder, last, words(last)
        return self.parts[test]

    def broken(self, test):
        return test in self.tests and self.tests[test].broken

    def seconds(self, tests):
        """Expected time of each test from its past runs. A test never seen gets the middle value of the others."""
        known = sorted(self.tests[t].seconds for t in tests if t in self.tests)
        middle = known[len(known) // 2] if known else 1.0
        return {t: max(self.tests[t].seconds if t in self.tests else middle, 0.01) for t in tests}

    def clues(self, tests, files):
        """{test: clues} in the order of NAMES, each from 0 to about 1."""
        files = files[:MOST_FILES]
        split = [split_file(f) for f in files]
        lasts, folders = {last for _, last in split}, {folder for folder, _ in split if folder}
        file_words = {w for w in (words(last) for _, last in split) if w}
        together = defaultdict(float)
        for f in files:
            for t, n in self.together.get(f, {}).items():
                together[t] += n / (self.changed[f] + 1)
        out = {}
        for t in tests:
            folder, last, w = self.split(t)
            p = self.tests.get(t)
            out[t] = (
                p.lately if p else 0.0,
                p.failed / (p.runs + 5) if p else 0.0,
                1 / (1 + self.builds - p.last_fail) if p and p.last_fail is not None else 0.0,
                float(last in lasts),
                max((len(w & x) / len(w | x) for x in file_words), default=0.0) if w else 0.0,
                float(bool(folder) and any(x.endswith(folder) for x in folders)),
                min(together.get(t, 0.0), 3.0),
                float(p is None),
            )
        return out

    def new_failures(self, results):
        """Tests that fail now and did not fail the last time they ran."""
        return {t for t, (_, failed) in results.items() if failed and not self.broken(t)}

    def add(self, files, results):
        """Take in a finished build: {test: (seconds, failed)}."""
        fresh = self.new_failures(results)
        for t, (seconds, failed) in results.items():
            p = self.tests.get(t)
            if p is None:
                p = self.tests[t] = Past(seconds)
            p.lately = FADE * p.lately + (1 - FADE) * failed
            p.failed += failed
            p.runs += 1
            p.broken = failed
            p.seconds = 0.7 * p.seconds + 0.3 * seconds
            if failed:
                p.last_fail = self.builds
        for f in files[:MOST_FILES]:
            self.changed[f] += 1
            for t in fresh:
                self.together[f][t] += 1
        self.builds += 1
