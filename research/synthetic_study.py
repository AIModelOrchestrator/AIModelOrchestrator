"""Synthetic study of DEO rules and the risk-control guarantee. Reproduces every number in the paper's synthetic section.

Run from backend/:  ../.venv/bin/python ../research/synthetic_study.py [--quick] [--out results.json]
All data are generated (see app/experiments/simulation.py). Nothing here is a measurement of a real LLM.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.experiments.risk_control import calibrate  # noqa: E402
from app.experiments.simulation import (  # noqa: E402
    SCENARIOS,
    Scenario,
    calibration_items,
    generate,
    run_rule,
    signal_quality,
)

ALPHA, DELTA = 0.02, 0.1   # main setting; the guarantee study also reports alpha = 0.01


def pct(x: float) -> float:
    return round(100 * x, 2)


def s1_main(n_test: int, n_cal: int, seed: int) -> dict:
    out = {}
    for name, sc in SCENARIOS.items():
        test = generate(sc, n_test, seed, extra_samples=2)
        cal = generate(sc, n_cal, seed + 1)
        base = run_rule(sc, test, "strong")
        rows = {"strong": base}
        rows["cheap"] = run_rule(sc, test, "cheap")
        rows["unanimous_k2"] = run_rule(sc, test, "unanimous", k=2)
        rows["unanimous_k3"] = run_rule(sc, test, "unanimous", k=3)
        rows["majority_k3"] = run_rule(sc, test, "majority", k=3)
        rows["progressive_k3"] = run_rule(sc, test, "progressive", k=3)
        rows["self_consistency_x3"] = run_rule(sc, test, "self_consistency", k=3)
        for label, lf in (("risk_controlled", False), ("risk_controlled_label_free", True)):
            res = calibrate(calibration_items(sc, cal, 3, lf), ALPHA, DELTA, seed=seed)
            r = run_rule(sc, test, "risk_controlled", accepted=res.accepted, k=3)
            r["accepted_patterns"] = sorted(res.accepted)
            rows[label] = r
        out[name] = {"rows": {k: {"acc_diff_pts": round(100 * (v["accuracy"] - base["accuracy"]), 2),
                                  "cost_pct_of_strong": pct(v["cost"] / base["cost"]),
                                  "escalation_pct": pct(v["escalation"]), "regret_pct": pct(v["regret"]),
                                  **({"accepted": v["accepted_patterns"]} if "accepted_patterns" in v else {})}
                              for k, v in rows.items()},
                     "strong_accuracy_pct": pct(base["accuracy"]),
                     "signal": {k: (None if v is None else round(v, 4)) for k, v in signal_quality(sc, test).items()}}
    return out


def s2_guarantee(n_pop: int, sizes: list[int], repeats: int, seed: int, alpha: float = ALPHA) -> dict:
    out = {}
    for name, sc in SCENARIOS.items():
        pop = generate(sc, n_pop, seed + 7)
        lab = calibration_items(sc, pop, 3, False)
        free = calibration_items(sc, pop, 3, True)
        # true population regret per pattern (labelled loss), used to score every chosen set
        reg: dict[str, int] = {}
        for pat, loss in lab:
            reg[pat] = reg.get(pat, 0) + loss

        def true_regret(accepted: set, reg: dict = reg) -> float:
            return sum(reg.get(p, 0) for p in accepted) / n_pop

        rng = random.Random(seed)
        per_n = {}
        for n in sizes:
            stats = {"labelled": [0, 0.0], "label_free": [0, 0.0], "naive_plugin": [0, 0.0]}
            for t in range(repeats):
                idx = rng.sample(range(n_pop), n)
                for key, src in (("labelled", lab), ("label_free", free)):
                    res = calibrate([src[i] for i in idx], alpha, DELTA, seed=t)
                    stats[key][0] += true_regret(res.accepted) > alpha
                    stats[key][1] += sum(1 for p, _ in lab if p in res.accepted) / n_pop
                # naive plug-in: accept every pattern whose EMPIRICAL loss rate on the same data is <= alpha
                c: dict[str, list[int]] = {}
                for i in idx:
                    p, loss = lab[i]
                    c.setdefault(p, [0, 0])
                    c[p][0] += 1
                    c[p][1] += loss
                naive = {p for p, (m, k) in c.items() if k / m <= alpha}
                stats["naive_plugin"][0] += true_regret(naive) > alpha
                stats["naive_plugin"][1] += sum(1 for p, _ in lab if p in naive) / n_pop
            per_n[n] = {k: {"violation_rate": round(v[0] / repeats, 3), "mean_accepted_share": round(v[1] / repeats, 3)}
                        for k, v in stats.items()}
        out[name] = per_n
    return out


def s3_sensitivity(n_test: int, seed: int) -> dict:
    rows = []
    for kappa in (0.1, 0.4, 0.7, 0.9):
        for sf in (0.0, 0.5, 1.0, 1.5):
            sc = Scenario("sweep", SCENARIOS["cross-provider"].tier, SCENARIOS["cross-provider"].strong,
                          sigma_family=sf, kappa=kappa)
            qs = generate(sc, n_test, seed, extra_samples=2)
            base = run_rule(sc, qs, "strong")
            u = run_rule(sc, qs, "unanimous", k=3)
            sc3 = run_rule(sc, qs, "self_consistency", k=3)
            sig = signal_quality(sc, qs)
            rows.append({"kappa": kappa, "sigma_family": sf,
                         "cross_provider_unanimous": {"acc_diff_pts": round(100 * (u["accuracy"] - base["accuracy"]), 2),
                                                      "cost_pct": pct(u["cost"] / base["cost"]), "regret_pct": pct(u["regret"])},
                         "self_consistency": {"acc_diff_pts": round(100 * (sc3["accuracy"] - base["accuracy"]), 2),
                                              "cost_pct": pct(sc3["cost"] / base["cost"]), "regret_pct": pct(sc3["regret"])},
                         "auroc_disagreement_k2": round(sig["auroc_disagreement_k2"], 3),
                         "agree_but_wrong_pct": pct(sig["agree_but_wrong"])})
    return {"rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default="synthetic_results.json")
    a = ap.parse_args()
    q = a.quick
    t0 = time.time()
    res = {"alpha": ALPHA, "delta": DELTA, "seed": 2026, "quick": q,
           "s1_main": s1_main(5000 if q else 40000, 1000 if q else 5000, 2026),
           "s2_guarantee": {f"alpha_{al}": s2_guarantee(20000 if q else 100000,
                                                        [200, 1000] if q else [200, 500, 1000, 2000, 5000],
                                                        30 if q else 400, 2026, al) for al in (0.01, 0.02)},
           "s3_sensitivity": s3_sensitivity(3000 if q else 20000, 2026)}
    Path(a.out).write_text(json.dumps(res, indent=1))
    print(f"wrote {a.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
