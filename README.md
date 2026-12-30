# skipproof

Running every test on every change is slow, but skipping some can let a broken one through unseen. skipproof picks the tests to run first from your build history, and replays past builds to show how often that choice would have missed a new failure.

![The demo page](demo/screenshot.png)

## Quick start

```sh
uv run skipproof demo          # offline, writes demo/index.html
uv run skipproof backtest runs.csv changes.csv
uv run skipproof pick runs.csv changes.csv --changed src/cart/Discount.java --share 0.2 --why
uv run pytest
```

`runs.csv` has the columns `build,test,seconds,failed` (0 or 1), oldest build first. `changes.csv` has `build,file`. Run `backtest` before you trust `pick`: results differ a lot between projects.

## How it works

1. Tests that failed last time always run, on top of the budget.
2. The rest are ranked. The default rule puts tests that failed recently first, weighed by how quick they are, then the quickest ones.
3. Tests are taken from the top while they fit the budget. The skipped ones should still run later, for example every night.
4. `backtest` replays your builds in order. Each one is ranked from earlier builds only.

`--rule learned` uses eight clues in a small logistic regression, such as whether a test's own file changed. No language model is used.

## Measured results

RTPTorrent: 3,298 builds that made a passing test fail, in 18 open-source Java projects. The table shows the share of them where the picked tests include at least one new failure. Every project counts the same. The learned rule was fitted without the project it is scored on.

| Budget | 5% | 10% | 20% | 30% | 50% | 75% |
|---|---|---|---|---|---|---|
| **Recently failed first (default)** | 44% | 54% | 65% | 73% | 82% | 88% |
| Learned | 45% | 54% | 66% | 73% | 82% | 88% |
| Shortest first | 36% | 45% | 53% | 60% | 71% | 84% |
| Random | 27% | 35% | 44% | 52% | 66% | 79% |

- **The miss rate is high.** At a 20% budget, 35% of breaking builds would have looked fine until the next full run. The real time spent there was 25%, since already failing tests run on top.
- **The learned rule did not win.** Its lead over the plain rule at 20% is between -2.4 and +4.9 points (95% interval). On SonarQube, kept aside until the end (1,177 breaking builds), it caught 49.8% against 50.6% for the plain rule and 46.7% for shortest first. So the plain rule is the default.
- **First-time failures are different.** Where none of the broken tests had failed before, shortest first caught 68% at 20%, learned 61%, the default 52% (214 builds, 9 projects). In SonarQube it was 80%, 82% and 75% (119 builds). This split was made after seeing the main result.

The form of the learned rule was chosen while looking at the first 19 projects, so its scores there may be a little kind. SonarQube played no part in that choice or in the weights. The default was switched to the plain rule after both results were in.

Repeat it with `uv run skipproof bench <folder>`, using the CSV files from the source below. It takes about 3 minutes and 300 MB of memory.

## Limits

- The replay adds every result to the history, as if skipped tests ran soon after. If they never run, results will be worse.
- The data has no finish times. In real life the build just before may still be running.
- Many builds have no list of changed files. On the 1,230 that do, the learned rule still has no clear lead.
- A new failure may be a flaky test and not a real bug. The data can't tell them apart.
- Java projects from the Travis CI years only. Other languages and newer projects were not tested.
- One project had fewer than 10 breaking builds and is not in the averages.

## Data

[RTPTorrent 1.1](https://zenodo.org/records/4046180) by Mattis, Rein, Dürsch and Hirschfeld (MSR 2020), CC BY 4.0. No raw data is in this repo. See [DATA_LICENSES.md](DATA_LICENSES.md). Code is MIT.
