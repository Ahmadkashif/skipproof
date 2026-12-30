# skipproof: spec

**User:** a developer or build engineer whose full test run is too slow to wait for on every change, and who won't skip tests without knowing the risk.

**Core idea:** choose tests from the project's own build history within a time budget, and replay past builds to show how often that choice would have missed a new failure.

## Criteria

1. `pick` reads two CSV files of past builds, takes a time budget, and lists the tests to run. Tests that failed last time always run, on top of the budget. No test is lost: each is broken, picked or skipped.
2. A build is ranked only from builds before it. Its own results never change what was picked for it.
3. `backtest` shows the share of breaking builds caught at six budgets, next to shortest first and random, and says plainly what would have been missed. It refuses when fewer than 10 breaking builds are left to measure.
4. Rules are measured on RTPTorrent. The learned rule is scored only on projects left out of its fit, plus one project kept for the end.
5. If the learned rule has no clear lead over the plain one, the plain one is the default and the page says so.
6. The real share of test time is reported as well as the budget.
7. `demo` works offline and writes one self-contained page, with recorded results and made-up examples both labelled.

## Out of scope

Reading source code or coverage, running the tests, splitting tests over machines, spotting flaky tests, and connectors to build services.
