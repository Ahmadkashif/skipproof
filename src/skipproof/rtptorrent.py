"""Read RTPTorrent, fit the weights and run the published test. Fitting needs numpy."""

import csv
import gzip
import json
import sys
import tempfile
from array import array
from pathlib import Path

from . import backtest, pick
from .history import NAMES

LAST = "SonarSource@sonarqube"  # kept out of every choice and scored once, at the end
SAME_BUILD = 2000  # jobs of one build have close numbers
LEAST = 10


def table(folder, name):
    p = Path(folder) / name
    if p.exists():
        return open(p, newline="", encoding="utf-8", errors="replace")
    return gzip.open(f"{p}.gz", "rt", newline="", encoding="utf-8", errors="replace")


def projects(folder):
    return sorted(p.name.removesuffix("-offenders.csv") for p in Path(folder).glob("*-offenders.csv"))


def jobs(rows):
    """(job, {test: (seconds, failed)}), as stored: the rows of a job sit together, the jobs are in no order."""
    now, found = None, {}
    for r in rows:
        try:
            seconds, failed = float(r[3]), float(r[5]) + float(r[6]) > 0
        except (ValueError, IndexError):
            continue
        if r[0] != now:
            if found:
                yield int(now), found
            now, found = r[0], {}
        a = found.get(r[1], (0.0, False))
        found[r[1]] = a[0] + seconds, a[1] or failed
    if found:
        yield int(now), found


def join(all_jobs, commits):
    """[[jobs of one build]] in time order. Jobs of the same commits with close numbers are one build."""
    out, last = [], {}
    for j in sorted(all_jobs):
        key = frozenset(commits.get(j, ()))
        b = last.get(key) if key else None
        if b is None or j - b[0] > SAME_BUILD:
            b = [j]
            out.append(b)
            last[key] = b
        else:
            b.append(j)
    return out


class Project:
    """Builds of one project in time order, without holding them all in memory."""

    def __init__(self, folder, name):
        self.name, self.where, self.tests = name, {}, {}
        self.file = tempfile.TemporaryFile()
        with table(folder, f"{name}.csv") as f:
            rows = csv.reader(f)
            next(rows)
            for job, found in jobs(rows):
                ids = array("I", (self.tests.setdefault(sys.intern(t), len(self.tests)) for t in found))
                self.where[job] = self.file.tell(), len(ids)
                self.file.write(ids.tobytes() + array("f", (s for s, _ in found.values())).tobytes() + bytes(x for _, x in found.values()))
        self.names = list(self.tests)
        commits, files = {}, {}
        with table(folder, "tr_all_built_commits.csv") as f:
            for row in list_rows(f):
                if int(row[0]) in self.where:
                    commits.setdefault(int(row[0]), set()).add(row[1])
        wanted = set().union(*commits.values())
        with table(folder, f"{name}-patches.csv") as f:
            for row in list_rows(f):
                if row[0] in wanted:
                    files.setdefault(row[0], set()).add(row[1])
        self.commits, self.files, self.builds = commits, files, join(self.where, commits)

    def __len__(self):
        return len(self.builds)

    def __iter__(self):
        for b in self.builds:
            changed = set().union(*(self.files.get(c, ()) for j in b for c in self.commits.get(j, ())))
            results = {}
            for j in b:
                at, n = self.where[j]
                self.file.seek(at)
                ids, seconds = array("I", self.file.read(4 * n)), array("f", self.file.read(4 * n))
                for i, s, x in zip(ids, seconds, self.file.read(n), strict=True):
                    t = self.names[i]
                    a = results.get(t, (0.0, False))
                    results[t] = max(a[0], s), a[1] or bool(x)
            yield sorted(changed), results


def list_rows(f):
    r = csv.reader(f)
    next(r)
    return r


def fit(samples, rounds=30, penalty=1.0):
    """Logistic regression by Newton steps. samples: [(clues, 1 if it broke, weight)]."""
    import numpy as np

    x, y, w = (np.vstack([s[0] for s in samples]), np.concatenate([s[1] for s in samples]), np.concatenate([s[2] for s in samples]))
    a = np.column_stack([np.ones(len(x)), x])
    w = w * len(w) / w.sum()
    ridge = penalty * np.eye(a.shape[1])
    ridge[0, 0] = 0
    b = np.zeros(a.shape[1])
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-np.clip(a @ b, -30, 30)))
        step = np.linalg.solve(a.T @ (a * (w * p * (1 - p))[:, None]) + ridge, a.T @ (w * (y - p)) - ridge @ b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return {"names": list(NAMES), "start": round(float(b[0]), 4), "weights": [round(float(v), 4) for v in b[1:]]}


def learn(project):
    """Clues of every test that was passing, in every build with a new failure. Each build weighs the same."""
    import numpy as np

    out = []

    def watch(clues, seconds, fresh):
        x = np.array(list(clues.values()), dtype=np.float32)
        out.append((x, np.array([t in fresh for t in clues], float), np.full(len(x), 1 / len(x))))

    neutral = {"names": list(NAMES), "start": 0.0, "weights": [0.0] * len(NAMES)}
    backtest.replay(neutral, project, len(project), 0.0, watch)
    return out


def average(by_project, rule, key="caught"):
    """Each project counts the same, however many builds it has."""
    each = [backtest.caught(rows, rule, key) for rows in by_project.values()]
    return [sum(v) / len(v) for v in zip(*each, strict=True)]


def summary(by_project):
    rules = list(pick.RULES)
    return {"builds": sum(map(len, by_project.values())), "projects": len(by_project), "caught": {r: average(by_project, r) for r in rules},
            "spent": {r: average(by_project, r, "spent") for r in rules},
            "each_failure": {r: average(by_project, r, "share") for r in rules}, "lead": {r: backtest.lead(by_project, r, 0.2) for r in rules if r != pick.LEARNED}}  # fmt: skip


def run(folder, out):
    data = {n: Project(folder, n) for n in projects(folder) if n != LAST}
    samples = {}
    for n, p in data.items():
        samples[n] = learn(p)
        print(f"{n}: {len(p):,} builds, {len(samples[n]):,} with a new failure", flush=True)
    rows, info = {}, {}
    for n, p in data.items():
        model = fit([s for m, v in samples.items() if m != n for s in v])
        got = backtest.replay(model, p, len(p))
        info[n] = {"builds": len(p), "tests": len(p.names), "new_failure_builds": len(got)}
        if len(got) >= LEAST:
            rows[n] = got
    model = fit([s for v in samples.values() for s in v])
    del samples, data
    p = Project(folder, LAST)
    final = backtest.replay(model, p, len(p))
    results = {"shares": backtest.SHARES, "warm_up": backtest.WARM_UP, "left_out": summary(rows),
               "with_files": summary({n: w for n, v in rows.items() if len(w := [r for r in v if r["files"]]) >= LEAST}),
               "first_time": summary({n: w for n, v in rows.items() if len(w := [r for r in v if r["first"]]) >= LEAST}),
               "by_project": {n: info[n] | ({"caught": {r: backtest.caught(rows[n], r) for r in pick.RULES}} if n in rows else {}) for n in info},
               "final": {"name": LAST, "all_builds": len(p), "tests": len(p.names), **summary({LAST: final}), "first_time": summary({LAST: [r for r in final if r["first"]]})}}  # fmt: skip
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.json").write_text(json.dumps(model, indent=1) + "\n")
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    return results
