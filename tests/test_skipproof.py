import csv
import json
import os
import re

import pytest

from skipproof import backtest, demo, pick
from skipproof.cli import main
from skipproof.history import NAMES, History, split_test, words

DATA = pick.DATA


def ok(**bad):
    """Results of three tests; name the ones that fail."""
    return {t: (s, t in bad) for t, s in (("a.AlphaTest", 1.0), ("a.BetaTest", 2.0), ("b.GammaTest", 7.0))} | {t: (s, True) for t, s in bad.items()}


def write(tmp_path, builds):
    with open(tmp_path / "runs.csv", "w", newline="") as f, open(tmp_path / "changes.csv", "w", newline="") as g:
        runs, changes = csv.writer(f), csv.writer(g)
        runs.writerow(["build", "test", "seconds", "failed"])
        changes.writerow(["build", "file"])
        for n, (files, results) in enumerate(builds):
            runs.writerows([n, t, s, int(x)] for t, (s, x) in results.items())
            changes.writerows([n, x] for x in files)
    return str(tmp_path / "runs.csv"), str(tmp_path / "changes.csv")


def test_names_are_split_for_java_and_python():
    assert split_test("org.shop.CartTest$Inner") == ("org/shop", "CartTest")
    assert split_test("tests/shop/test_cart.py::test_total") == ("tests/shop", "test_cart")
    assert words("HTTPCardCheckTest") == {"http", "card", "check"}


def test_clues_by_hand():
    h = History()
    h.add(["src/a/Alpha.java"], ok())
    h.add(["src/a/Alpha.java"], ok(**{"a.AlphaTest": 1.0}))
    h.add([], ok())
    c = dict(zip(NAMES, h.clues(["a.AlphaTest"], ["src/a/Alpha.java", "x/AlphaTest.java"])["a.AlphaTest"], strict=True))
    assert c == pytest.approx({"lately": 0.16, "rate": 1 / 8, "near": 1 / 3, "own_file": 1, "words": 1, "folder": 1, "together": 1 / 3, "new": 0})
    assert dict(zip(NAMES, h.clues(["n.NewTest"], [])["n.NewTest"], strict=True))["new"] == 1


def test_a_failure_is_new_only_when_the_test_passed_before():
    h = History()
    bad = ok(**{"b.GammaTest": 7.0})
    assert h.new_failures(bad) == {"b.GammaTest"}
    h.add([], bad)
    assert h.new_failures(bad) == set()
    h.add([], ok())
    assert h.new_failures(bad) == {"b.GammaTest"}


def test_budget_skips_what_does_not_fit_and_goes_on():
    assert pick.fill(["big", "small", "mid", "tiny"], {"big": 9, "small": 1, "mid": 4, "tiny": 1}, 2) == ["small", "tiny"]
    assert pick.fill(["a"], {"a": 1}, 0.5) == []


def test_replay_ranks_before_it_learns_the_result():
    """Swapping what fails in a build must not change what was picked for it, only what was caught."""
    calm = [([], ok()) for _ in range(10)]
    quick = backtest.replay(pick.load(), [*calm, ([], ok(**{"a.AlphaTest": 1.0}))], 11, 0.5)
    slow = backtest.replay(pick.load(), [*calm, ([], ok(**{"b.GammaTest": 7.0}))], 11, 0.5)
    i = backtest.SHARES.index(0.3)
    for rule in ("recently failed first", "shortest first"):
        assert quick[0]["caught"][rule][i] and not slow[0]["caught"][rule][i]
    assert quick[0]["first"]


def test_broken_tests_run_on_top_and_nothing_is_lost():
    h = History()
    h.add([], ok(**{"b.GammaTest": 7.0}))
    tests = list(ok())
    broken, chosen, skipped, _, _ = pick.pick(pick.load(), h, tests, [], 0.4)
    assert (broken, chosen, skipped) == (["b.GammaTest"], ["a.AlphaTest"], ["a.BetaTest"])


def test_real_time_counts_the_broken_tests_too():
    calm = [([], ok()) for _ in range(9)]
    gamma, both = ok(**{"b.GammaTest": 7.0}), ok(**{"b.GammaTest": 7.0, "a.AlphaTest": 1.0})
    row = backtest.replay(pick.load(), [*calm, ([], gamma), ([], both)], 11, 0.9)[-1]
    i = backtest.SHARES.index(0.5)
    assert row["caught"]["shortest first"][i]
    assert row["spent"]["shortest first"][i] == pytest.approx((7 + 1) / 10)


def test_learned_rule_looks_at_the_change():
    h = History()
    for files, results in demo.invented():
        h.add(files, results)
    tests, model = sorted(h.tests), pick.load()
    a, b = (pick.order(model, h, tests, [f], "learned")[0] for f in ("src/shop/search/Ranking.java", "src/shop/mail/Receipt.java"))
    assert a.index("shop.search.RankingTest") < b.index("shop.search.RankingTest")
    plain = [pick.order(model, h, tests, [f])[0] for f in ("src/shop/search/Ranking.java", "src/shop/mail/Receipt.java")]
    assert plain[0] == plain[1]


def test_backtest_and_pick_commands(tmp_path, capsys):
    runs, changes = write(tmp_path, demo.invented())
    assert main(["backtest", runs, changes]) == 0
    said = capsys.readouterr().out
    assert re.search(r"it would have missed \d+% of them", said) and "95% interval" in said
    assert main(["pick", runs, changes, "--changed", "src/shop/cart/Discount.java", "--share", "0.2", "--rule", "learned", "--why"]) == 0
    got = capsys.readouterr()
    assert "shop.cart.DiscountTest" in got.out.splitlines()
    assert "Run the skipped ones later" in got.err


def test_too_little_history_is_refused(tmp_path, capsys):
    assert main(["backtest", *write(tmp_path, [([], ok())] * 30)]) == 2
    assert "At least 10 are needed" in capsys.readouterr().err


@pytest.mark.parametrize("text, said", [("build,test\n", "needs the columns"), ("build,test,seconds,failed\n1,a,x,0\n", "must be a number"), ("build,test,seconds,failed\n1,a,1,yes\n", "0 or 1"), ("build,test,seconds,failed\n", "no builds")])
def test_bad_files_are_explained(tmp_path, capsys, text, said):
    (tmp_path / "r.csv").write_text(text)
    (tmp_path / "c.csv").write_text("build,file\n")
    assert main(["backtest", str(tmp_path / "r.csv"), str(tmp_path / "c.csv")]) == 2
    assert said in capsys.readouterr().err


def test_shuffled_jobs_come_back_as_builds_in_order(tmp_path):
    from skipproof.rtptorrent import Project

    head = "travisJobId,testName,index,duration,count,failures,errors,skipped\n"
    (tmp_path / "x@y.csv").write_text(head + "900,T,0,2.0,1,0,0,0\n11,T,0,1.0,1,0,1,0\n11,U,1,1.5,1,0,0,0\n10,T,0,3.0,1,0,0,0\n")
    (tmp_path / "tr_all_built_commits.csv").write_text("tr_job_id,git_commit_id\n10,s1\n11,s1\n900,s2\n77,s9\n")
    (tmp_path / "x@y-patches.csv").write_text("sha,name\ns1,b.java\ns1,a.java\ns2,c.java\ns9,z.java\n")
    assert list(Project(tmp_path, "x@y")) == [(["a.java", "b.java"], {"T": (3.0, True), "U": (1.5, False)}), (["c.java"], {"T": (2.0, False)})]


def test_fit_finds_the_clue_that_matters():
    np = pytest.importorskip("numpy")
    from skipproof.rtptorrent import fit

    x = np.random.default_rng(1).random((4000, len(NAMES)))
    y = (x[:, 2] + 0.1 * x[:, 3] > 0.8).astype(float)
    m = fit([(x, y, np.ones(len(x)))])
    assert max(range(len(NAMES)), key=lambda i: m["weights"][i]) == 2


def test_demo_is_self_contained_and_labelled(tmp_path, capsys):
    out = tmp_path / "index.html"
    assert main(["demo", "--out", str(out)]) == 0
    said, page = capsys.readouterr().out, out.read_text()
    assert "Recorded results" in said and "made-up change" in said
    assert "A made-up shop project" in page and "/*DATA*/null" not in page
    assert not re.findall(r'(?:src|href)\s*=\s*["\']|url\(|@import|fetch\(|https?://', page)


def test_claims_match_the_results():
    r = json.loads((DATA / "results.json").read_text())
    i = r["shares"].index(0.2)
    low, high = r["left_out"]["lead"][pick.DEFAULT]
    assert low < 0 < high, "the learned rule has no clear lead, as the page says"
    assert r["final"]["caught"]["learned"][i] < r["final"]["caught"][pick.DEFAULT][i]
    assert r["left_out"]["spent"][pick.DEFAULT][i] > 0.2, "the page says the real time is above the budget"
    for part in (r, r["final"]):
        c = part["first_time"]["caught"]
        assert c["shortest first"][i] > c[pick.DEFAULT][i]


def test_no_project_data_is_shipped():
    assert {p.name for p in DATA.iterdir()} == {"model.json", "results.json", "page.html"}


@pytest.mark.skipif("RTPTORRENT" not in os.environ, reason="set RTPTORRENT to the folder of CSV files to repeat the real run")
def test_published_results_repeat(tmp_path):
    assert main(["bench", os.environ["RTPTORRENT"], "--out", str(tmp_path)]) == 0
    for name in ("model.json", "results.json"):
        assert json.loads((tmp_path / name).read_text()) == json.loads((DATA / name).read_text())
