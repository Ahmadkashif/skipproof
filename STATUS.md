# Status

**State:** done.

**Tests:** `uv run pytest` from a clean copy: 19 passed, 1 skipped. The skipped test repeats the real run and needs the RTPTorrent tables: see below.

**Demo:** `uv run skipproof demo`, offline, under a second, writes `demo/index.html`.

| Criterion | Evidence |
|---|---|
| 1. Pick within a budget, broken tests on top, none lost | `test_budget_skips_what_does_not_fit_and_goes_on`, `test_broken_tests_run_on_top_and_nothing_is_lost`, `test_backtest_and_pick_commands`, `test_bad_files_are_explained` |
| 2. Earlier builds only | `test_replay_ranks_before_it_learns_the_result` |
| 3. Backtest shows misses, refuses thin history | `test_backtest_and_pick_commands`, `test_too_little_history_is_refused` |
| 4. Real, held-out scores | `test_published_results_repeat` (with `RTPTORRENT` set), `test_shuffled_jobs_come_back_as_builds_in_order` |
| 5. Plain rule is the default when the learned one has no clear lead | `test_claims_match_the_results` |
| 6. Real time reported | `test_real_time_counts_the_broken_tests_too`, `test_claims_match_the_results` |
| 7. Self-contained, labelled page | `test_demo_is_self_contained_and_labelled`, page viewed at 1100 and 500 pixels wide |

**Known gaps**

- At a 20% budget 35% of breaking builds are missed until the next full run.
- The learned rule has no clear lead over "recently failed first".
- Flaky tests can't be told from real bugs in this data.
- Finish times are not in the data, so the replay assumes each build is known before the next starts.
