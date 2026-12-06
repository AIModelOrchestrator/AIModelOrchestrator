"""A controlled SYNTHETIC generator for studying escalation rules. It is not a model of any real LLM.

Why it exists: (1) to check that the finite-sample guarantee in `risk_control` holds in practice, and (2) to show how
the conclusions of the paper depend on the two quantities that real data decides, namely how correlated the models'
errors are and how often they share the same wrong answer. Every number it produces is a property of the assumptions
below; none is evidence about how real models behave.

Generative model, per query q with K answer options:
  difficulty  theta ~ N(0,1), shared by every model;
  model m is right with probability sigmoid(skill_m - slope*theta + u_family(q) + u_model(q)),
      u_family ~ N(0, sigma_family) shared inside a developer, u_model ~ N(0, sigma_model) private to a model;
  a wrong model picks the query's shared "attractor" wrong option with probability kappa, else a uniform wrong option.
Repeated samples of the SAME model share u_model(q) and differ only in the final coin flip.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

K_OPTIONS = 4


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True)
class ModelSpec:
    name: str
    family: str
    skill: float
    cost: float


@dataclass
class Scenario:
    name: str
    tier: list[ModelSpec]
    strong: ModelSpec
    slope: float = 1.2
    sigma_family: float = 0.5
    sigma_model: float = 0.5
    kappa: float = 0.4


def cheap(name: str, family: str, skill: float = 1.6) -> ModelSpec:
    return ModelSpec(name, family, skill, 1.0)


STRONG = ModelSpec("strong", "S", 3.2, 20.0)

SCENARIOS = {
    "cross-provider": Scenario("cross-provider", [cheap("a", "F1"), cheap("b", "F2"), cheap("c", "F3")], STRONG),
    "same-developer": Scenario("same-developer", [cheap("a", "F1"), cheap("b", "F1"), cheap("c", "F1")], STRONG),
    "cross-provider, shared misconceptions": Scenario(
        "cross-provider, shared misconceptions", [cheap("a", "F1"), cheap("b", "F2"), cheap("c", "F3")], STRONG,
        kappa=0.85),
    "weak third member": Scenario(
        "weak third member", [cheap("a", "F1"), cheap("b", "F2"), cheap("c", "F3", skill=-0.2)], STRONG),
}


@dataclass
class Query:
    truth: int
    answers: dict[str, int]           # one answer per model (the first sample)
    extra_samples: list[int] = field(default_factory=list)   # more samples of the first tier model


def _answer(rng: random.Random, p_right: float, truth: int, attractor: int, kappa: float) -> int:
    if rng.random() < p_right:
        return truth
    if rng.random() < kappa:
        return attractor
    return rng.choice([o for o in range(K_OPTIONS) if o != truth])


def generate(sc: Scenario, n: int, seed: int, extra_samples: int = 0) -> list[Query]:
    rng = random.Random(seed)
    out: list[Query] = []
    models = [*sc.tier, sc.strong]
    for _ in range(n):
        truth = rng.randrange(K_OPTIONS)
        attractor = rng.choice([o for o in range(K_OPTIONS) if o != truth])
        theta = rng.gauss(0, 1)
        u_fam: dict[str, float] = {}
        ans, latent = {}, {}
        for m in models:
            if m.family not in u_fam:
                u_fam[m.family] = rng.gauss(0, sc.sigma_family)
            latent[m.name] = m.skill - sc.slope * theta + u_fam[m.family] + rng.gauss(0, sc.sigma_model)
            ans[m.name] = _answer(rng, _sigmoid(latent[m.name]), truth, attractor, sc.kappa)
        extra = [_answer(rng, _sigmoid(latent[sc.tier[0].name]), truth, attractor, sc.kappa)
                 for _ in range(extra_samples)]
        out.append(Query(truth, ans, extra))
    return out


def vote(answers: list[int]) -> tuple[int, str]:
    """Plurality answer and agreement pattern (AA, AAB, ABC, ...) with ties broken by first occurrence."""
    c = Counter(answers)
    top = max(c.values())
    winner = next(a for a in answers if c[a] == top)
    pat = "".join(sorted((str(v) for v in c.values()), reverse=True))
    return winner, pat


def auroc(scores: list[float], positives: list[bool]) -> float | None:
    """P(score of a random positive > score of a random negative), ties count half. None if one class is empty."""
    pos = [s for s, y in zip(scores, positives, strict=True) if y]
    neg = [s for s, y in zip(scores, positives, strict=True) if not y]
    if not pos or not neg:
        return None
    pairs = sorted([(s, 1) for s in pos] + [(s, 0) for s in neg])
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg = (i + j + 1) / 2                      # average 1-based rank of the tie block
        rank_sum += avg * sum(y for _, y in pairs[i:j])
        i = j
    return (rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


@dataclass
class Outcome:
    correct: bool
    cost: float
    escalated: bool
    regret: bool                      # returned a wrong cheap answer although the strong model was right


def run_rule(sc: Scenario, qs: list[Query], rule: str, accepted: set | None = None, k: int = 3) -> dict:
    """rule: strong | cheap | unanimous | majority | progressive | self_consistency | risk_controlled."""
    s_name, c_all = sc.strong.name, [m.name for m in sc.tier]
    outs: list[Outcome] = []
    for q in qs:
        s_ans = q.answers[s_name]
        if rule == "strong":
            outs.append(Outcome(s_ans == q.truth, sc.strong.cost, False, False))
            continue
        if rule == "cheap":
            a = q.answers[c_all[0]]
            outs.append(Outcome(a == q.truth, sc.tier[0].cost, False, False))
            continue
        if rule == "self_consistency":
            samples = [q.answers[c_all[0]], *q.extra_samples][:k]
            cost = sc.tier[0].cost * len(samples)
            w, pat = vote(samples)
            accept = len(set(samples)) == 1
        elif rule == "progressive":
            two = [q.answers[n] for n in c_all[:2]]
            cost = sum(m.cost for m in sc.tier[:2])
            if two[0] == two[1]:
                w, accept = two[0], True
            else:
                three = [*two, q.answers[c_all[2]]]
                cost += sc.tier[2].cost
                w, pat = vote(three)
                accept = pat == "21"
        else:
            tier = sc.tier[:k]
            ans = [q.answers[m.name] for m in tier]
            cost = sum(m.cost for m in tier)
            w, pat = vote(ans)
            if rule == "unanimous":
                accept = len(set(ans)) == 1
            elif rule == "majority":
                accept = pat in ("3", "21") if k == 3 else pat == "2"
            elif rule == "risk_controlled":
                accept = pat in (accepted or set())
            else:
                raise ValueError(rule)
        if accept:
            outs.append(Outcome(w == q.truth, cost, False, w != q.truth and s_ans == q.truth))
        else:
            outs.append(Outcome(s_ans == q.truth, cost + sc.strong.cost, True, False))
    n = len(outs)
    return {"accuracy": sum(o.correct for o in outs) / n, "cost": sum(o.cost for o in outs) / n,
            "escalation": sum(o.escalated for o in outs) / n, "regret": sum(o.regret for o in outs) / n}


def calibration_items(sc: Scenario, qs: list[Query], k: int = 3, label_free: bool = False) -> list[tuple[str, int]]:
    """(pattern, loss) per query for the k-model tier. Loss = accepted answer would be wrong although the strong
    model is right (labelled), or would differ from the strong answer (label-free proxy)."""
    items = []
    for q in qs:
        w, pat = vote([q.answers[m.name] for m in sc.tier[:k]])
        s = q.answers[sc.strong.name]
        loss = (w != s) if label_free else (w != q.truth and s == q.truth)
        items.append((pat, int(loss)))
    return items


def signal_quality(sc: Scenario, qs: list[Query]) -> dict:
    """How well does disagreement flag a wrong first cheap model, and how often do models agree and still err."""
    c = [m.name for m in sc.tier]
    wrong = [q.answers[c[0]] != q.truth for q in qs]
    dis2 = [float(q.answers[c[0]] != q.answers[c[1]]) for q in qs]
    unanimous = [len({q.answers[n] for n in c}) == 1 for q in qs]
    avw = sum(1 for q, u in zip(qs, unanimous, strict=True) if u and q.answers[c[0]] != q.truth) / len(qs)
    avw_strong_right = sum(1 for q, u in zip(qs, unanimous, strict=True)
                           if u and q.answers[c[0]] != q.truth and q.answers[sc.strong.name] == q.truth) / len(qs)
    return {"auroc_disagreement_k2": auroc(dis2, wrong), "agree_but_wrong": avw,
            "agree_but_wrong_strong_right": avw_strong_right}
