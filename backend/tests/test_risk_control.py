"""Risk control: exact p-values, the finite-sample guarantee on a known model, and the label-free bound."""
import math
import random

import pytest

from app.experiments.risk_control import binom_cdf, calibrate, true_risk


def test_binom_cdf_matches_direct_sum():
    for n, k, p in [(10, 3, 0.2), (50, 0, 0.02), (200, 6, 0.02), (30, 30, 0.5)]:
        direct = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        assert binom_cdf(k, n, p) == pytest.approx(direct, rel=1e-9)
    assert binom_cdf(-1, 10, 0.3) == 0.0 and binom_cdf(10, 10, 0.3) == 1.0
    assert 0.0 <= binom_cdf(500, 100_000, 0.02) <= 1.0          # large n does not overflow


def test_too_little_data_escalates_everything():
    assert calibrate([("AA", 0)] * 3).accepted == set()


def test_needs_evidence_before_accepting():
    # 40 clean observations cannot show risk <= 1% at 90% confidence; 2000 can.
    assert calibrate([("AA", 0)] * 40, alpha=0.01, delta=0.1).accepted == set()
    assert calibrate([("AA", 0)] * 2000, alpha=0.01, delta=0.1).accepted == {"AA"}


def test_a_risky_pattern_is_not_accepted():
    data = [("AA", 0)] * 1500 + [("AB", 1)] * 300 + [("AB", 0)] * 300
    assert calibrate(data, alpha=0.02, delta=0.1, seed=3).accepted == {"AA"}


def test_rejects_bad_parameters():
    with pytest.raises(ValueError):
        calibrate([("a", 0)] * 10, alpha=0.0)
    with pytest.raises(ValueError):
        calibrate([("a", 0)] * 10, delta=1.0)


def _model():
    # pattern -> (probability of the pattern, loss rate given the pattern)
    pats = {"AA": (0.55, 0.004), "AAB": (0.15, 0.03), "ABC": (0.12, 0.10), "AB": (0.18, 0.22)}
    return {p: v[0] for p, v in pats.items()}, {p: v[1] for p, v in pats.items()}


def _draw(rng, probs, loss, n):
    keys, w = list(probs), [probs[k] for k in probs]
    out = []
    for _ in range(n):
        p = rng.choices(keys, w)[0]
        out.append((p, int(rng.random() < loss[p])))
    return out


@pytest.mark.parametrize("alpha,delta", [(0.01, 0.1), (0.02, 0.2)])
def test_guarantee_holds_on_a_known_model(alpha, delta):
    """Over many independent calibration samples, the chosen set's TRUE risk exceeds alpha at most about delta of the time."""
    probs, loss = _model()
    rng = random.Random(11)
    trials, viol, accepted_any = 300, 0, 0
    for t in range(trials):
        res = calibrate(_draw(rng, probs, loss, 1500), alpha=alpha, delta=delta, seed=t)
        viol += true_risk(res.accepted, probs, loss) > alpha
        accepted_any += bool(res.accepted)
    assert viol / trials <= delta + 0.05          # 0.05 = Monte-Carlo slack for 300 trials
    assert accepted_any > 0                       # and the rule is not trivially "always escalate"


def test_label_free_proxy_is_conservative():
    """regret = (cheap wrong and strong right) is contained in (cheap differs from strong), so the proxy risk is >= regret."""
    rng = random.Random(5)
    for _ in range(2000):
        cheap_ok, strong_ok = rng.random() < 0.8, rng.random() < 0.9
        same = (cheap_ok and strong_ok) or (not cheap_ok and not strong_ok and rng.random() < 0.7)
        regret = (not cheap_ok) and strong_ok
        differs = not same
        assert (not regret) or differs
