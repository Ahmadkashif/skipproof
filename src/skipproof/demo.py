"""The demo: recorded RTPTorrent results, and a pick for a made-up shop project."""

import json
import random
from pathlib import Path

from . import pick
from .cli import reason
from .history import History

DATA = Path(__file__).parent / "data"
AREAS = {"cart": ["Cart", "Discount", "CartTotals"], "payment": ["Payment", "Refund", "CardCheck", "Invoice"], "stock": ["Stock", "Warehouse", "Reorder"],
         "account": ["Login", "Password", "Profile"], "search": ["Search", "Ranking", "Filters"], "mail": ["Receipt", "Newsletter"], "checkout": ["Checkout", "Address", "Shipping"]}  # fmt: skip
CHANGES = {"A discount rule": ["src/shop/cart/Discount.java", "src/shop/cart/CartTotals.java"], "Card payments": ["src/shop/payment/CardCheck.java"],
           "Search ranking": ["src/shop/search/Ranking.java", "conf/search.yaml"], "Only the readme": ["README.md"]}  # fmt: skip


def invented(builds=240, seed=5):
    """A made-up history: a change to a file sometimes breaks its own test, or the checkout tests that use it."""
    rng = random.Random(seed)
    tests = {f"shop.{a}.{n}Test": rng.uniform(1, 9) for a, names in AREAS.items() for n in names}
    tests |= {"shop.checkout.WholeOrderTest": 95.0, "shop.payment.BankLinkTest": 60.0, "shop.search.BigCatalogTest": 70.0}
    out = []
    for _ in range(builds):
        area = rng.choice(list(AREAS))
        name = rng.choice(AREAS[area])
        bad = {f"shop.{area}.{name}Test"} if rng.random() < 0.16 else set()
        if area in ("cart", "payment") and rng.random() < 0.12:
            bad.add("shop.checkout.WholeOrderTest")
        out.append(([f"src/shop/{area}/{name}.java"], {t: (round(s * rng.uniform(0.9, 1.1), 2), t in bad) for t, s in tests.items()}))
    out.append(([], {t: (round(s, 2), False) for t, s in tests.items()}))  # everything passes before the change
    return out


def run(out):
    model, r, h = pick.load(), json.loads((DATA / "results.json").read_text()), History()
    for files, results in invented():
        h.add(files, results)
    tests, plans = sorted(h.tests), []
    for name, files in CHANGES.items():
        plan = {"name": name, "files": files, "ranked": {}}
        for rule in (pick.DEFAULT, pick.LEARNED):
            ranked, seconds, clues = pick.order(model, h, tests, files, rule)
            plan["ranked"][rule] = [[t.removeprefix("shop."), round(seconds[t], 1), reason(clues[t])] for t in ranked]
        plans.append(plan)
    blob = json.dumps({"results": r, "plans": plans}, separators=(",", ":")).replace("<", "\\u003c")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text((DATA / "page.html").read_text().replace("/*DATA*/null", blob))
    a, f = r["left_out"], r["final"]
    lines = ["Recorded results of the held-out test (not recomputed here).",
             f"{a['builds']:,} real builds that broke a passing test, in {a['projects']} open-source projects. Share caught, by budget:", "",
             f"{'':<24}" + "".join(f"{s:>6.0%}" for s in r["shares"])]  # fmt: skip
    lines += [f"{k:<24}" + "".join(f"{v:>6.0%}" for v in a["caught"][k]) for k in pick.RULES]
    i = r["shares"].index(0.2)
    lines += ["", f"A budget is a share of the test time. Tests that were already failing run on top, so a 20% budget really spent {a['spent'][pick.DEFAULT][i]:.0%}."]
    c = f["caught"]
    lines += ["", f"SonarQube, kept for the end: {c[pick.DEFAULT][i]:.0%} at a 20% budget, learned rule {c[pick.LEARNED][i]:.0%}, shortest first {c['shortest first'][i]:.0%}."]
    files = CHANGES["A discount rule"]
    _, chosen, _, clues, seconds = pick.pick(model, h, tests, files, 0.2, pick.LEARNED)
    lines += ["", f"Picked now with the learned rule, for a made-up change to {files[0]}: {len(chosen)} of {len(tests)} tests, {sum(seconds[t] for t in chosen):.0f} of {sum(seconds.values()):.0f} seconds."]
    lines += [f"  {t:<34}{reason(clues[t])}" for t in chosen[:6]]
    return "\n".join(lines)
