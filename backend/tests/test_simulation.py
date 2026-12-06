
from app.experiments.simulation import (
    SCENARIOS,
    auroc,
    calibration_items,
    generate,
    run_rule,
    signal_quality,
    vote,
)


def test_vote_patterns():
    assert vote([1, 1, 1]) == (1, "3")
    assert vote([1, 1, 2]) == (1, "21")
    assert vote([3, 1, 2]) == (3, "111")


def test_auroc_known_values():
    assert auroc([0.1, 0.2, 0.8, 0.9], [False, False, True, True]) == 1.0
    assert auroc([0.9, 0.8, 0.2, 0.1], [False, False, True, True]) == 0.0
    assert auroc([0.5, 0.5, 0.5, 0.5], [True, False, True, False]) == 0.5
    assert auroc([0.1, 0.2], [True, True]) is None


def test_generation_is_reproducible_and_strong_beats_cheap():
    sc = SCENARIOS["cross-provider"]
    a, b = generate(sc, 2000, seed=3), generate(sc, 2000, seed=3)
    assert [q.answers for q in a] == [q.answers for q in b]
    assert run_rule(sc, a, "strong")["accuracy"] > run_rule(sc, a, "cheap")["accuracy"] + 0.1


def test_same_developer_tiers_err_together_more():
    cross = signal_quality(SCENARIOS["cross-provider"], generate(SCENARIOS["cross-provider"], 20000, 1))
    same = signal_quality(SCENARIOS["same-developer"], generate(SCENARIOS["same-developer"], 20000, 1))
    assert same["agree_but_wrong"] > cross["agree_but_wrong"]


def test_unanimous_saves_cost_and_escalation_costs_are_counted():
    sc = SCENARIOS["cross-provider"]
    qs = generate(sc, 5000, 2)
    u = run_rule(sc, qs, "unanimous", k=2)
    assert 0 < u["escalation"] < 1 and u["cost"] < run_rule(sc, qs, "strong")["cost"] * 1.2
    assert run_rule(sc, qs, "risk_controlled", accepted=set(), k=3)["escalation"] == 1.0


def test_calibration_loss_proxy_is_an_upper_bound():
    sc = SCENARIOS["cross-provider"]
    qs = generate(sc, 3000, 4)
    lab = calibration_items(sc, qs, label_free=False)
    free = calibration_items(sc, qs, label_free=True)
    assert all(f >= lb for (_, lb), (_, f) in zip(lab, free, strict=True))
