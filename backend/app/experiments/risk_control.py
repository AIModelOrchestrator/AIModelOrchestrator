"""Risk-controlled acceptance for DEO (a Learn-then-Test construction). Pure functions, no dependencies.

Setting. Every query yields an agreement *pattern* (for example "AA", "AAB", or the voted label plus a pattern).
A rule accepts the cheap answer for a set A of patterns and escalates all others. The *regret* of a rule is

    R(A) = P(pattern in A and the cheap answer is wrong and the strong answer is right).

Guarantee (Proposition 1 in the paper). Given an exchangeable calibration sample, `calibrate` returns a set A_hat with

    P( R(A_hat) <= alpha ) >= 1 - delta,

where the probability is over the draw of the calibration sample. The empty set (escalate everything) always has
regret 0, so a valid answer always exists. The label-free variant uses the loss "pattern in A and the cheap answer
differs from the strong answer". Because {wrong and strong right} is a subset of {differs}, that proxy risk is an
upper bound on regret, so controlling it controls regret at the same level (more conservatively).

Method. Split the calibration data in two. On the first half, order patterns from safest to riskiest by a smoothed
estimate of their loss rate. That fixes a nested sequence A_1 < A_2 < ... < A_m. On the second half, test
H_j: R(A_j) > alpha one set at a time, in order, with an exact binomial p-value, and stop at the first j that is
not rejected (fixed-sequence testing, which needs no multiplicity correction).

Assumptions the guarantee needs, and what breaks it: calibration and deployment queries are exchangeable (no drift),
the second half is not used to choose the order, and the loss is observed for every calibration query (so the
strong model must be called on all of them during calibration, not only on escalations).
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(Bin(n, p) <= k), computed in log space so it is stable for large n."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    lp, lq = math.log(p), math.log1p(-p)
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq
            for i in range(k + 1)]
    m = max(logs)
    return min(1.0, math.exp(m) * sum(math.exp(x - m) for x in logs))


@dataclass
class RiskControlResult:
    accepted: set = field(default_factory=set)          # patterns for which the cheap answer is accepted
    alpha: float = 0.0
    delta: float = 0.0
    n_order: int = 0                                    # calibration items used to order the patterns
    n_test: int = 0                                     # calibration items used to test them
    order: list = field(default_factory=list)           # patterns, safest first
    p_values: list = field(default_factory=list)        # p-value of each nested set, in order (None once stopped)
    note: str = ""


def calibrate(items: Sequence[tuple[Hashable, int]], alpha: float = 0.02, delta: float = 0.1,
              seed: int = 0, order_fraction: float = 0.5) -> RiskControlResult:
    """items: (pattern, loss) per calibration query, loss in {0, 1}. Returns the accepted pattern set."""
    if not 0 < alpha < 1 or not 0 < delta < 1:
        raise ValueError("alpha and delta must be in (0, 1)")
    if not 0.1 <= order_fraction <= 0.9:
        raise ValueError("order_fraction must be in [0.1, 0.9]")
    data = list(items)
    res = RiskControlResult(alpha=alpha, delta=delta)
    if len(data) < 4:
        res.note = "Too few calibration items: escalate everything."
        return res
    rng = random.Random(seed)
    rng.shuffle(data)
    cut = max(1, min(len(data) - 1, int(len(data) * order_fraction)))
    first, second = data[:cut], data[cut:]
    res.n_order, res.n_test = len(first), len(second)

    # 1) Order patterns on the first half by a smoothed loss rate (Laplace), safest first. Ties: more data first.
    cnt: dict = defaultdict(lambda: [0, 0])
    for pat, loss in first:
        cnt[pat][0] += 1
        cnt[pat][1] += int(loss)
    unseen = {p for p, _ in second} - set(cnt)          # patterns never seen in the first half stay escalated
    order = sorted(cnt, key=lambda p: ((cnt[p][1] + 1) / (cnt[p][0] + 2), -cnt[p][0], str(p)))
    res.order = order

    # 2) Fixed-sequence test on the second half over the nested sets A_j = first j patterns.
    n2 = len(second)
    accepted: set = set()
    k = 0                                               # losses on the second half inside the current set
    by_pat: dict = defaultdict(int)
    for pat, loss in second:
        by_pat[pat] += int(loss)
    for pat in order:
        k += by_pat.get(pat, 0)
        p = binom_cdf(k, n2, alpha)                     # valid p-value for H_j: R(A_j) > alpha (monotone in j)
        if p <= delta:
            accepted.add(pat)
            res.p_values.append(p)
        else:
            res.p_values.append(None)
            break
    res.accepted = accepted
    if unseen:
        res.note = f"{len(unseen)} pattern(s) appear only in the test half and stay escalated."
    return res


def true_risk(accepted: set, pattern_probs: dict, loss_given_pattern: dict) -> float:
    """Exact R(A) for a known generative model (used by the tests and the simulation study)."""
    return sum(pattern_probs[p] * loss_given_pattern[p] for p in accepted if p in pattern_probs)
