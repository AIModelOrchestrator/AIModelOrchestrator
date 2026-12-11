"""Lenient grading of short-answer questions answered in full sentences.

Problem it solves: chat models rarely reply with just "408". They write "17 × 24 = 408." or a LaTeX-formatted
explanation. Comparing the whole reply with the ground truth marks all of that wrong. Here the reply is checked for
the ground truth as its *final answer*:

* number or list of numbers (also fractions, units ignored): the last numbers in the reply, or the numbers in its
  last line, must equal the ground truth (so "2 x 3 = 6" is not a match for "5", and 408.0 equals 408, 0.75 equals 3/4);
* yes / no / true / false: the verdict stated in the reply's last sentence, else its first verdict word;
* everything else (words, phrases, complexities, code values): the ground truth must appear in the reply, ignoring
  case, punctuation, articles, hyphens, plurals and simple verb endings. Matching is on whole words.

It is a heuristic and can be wrong in both directions: a reply that mentions the right answer and then rejects it, or
that lists several options including the right one, can pass. Use "Canonical answers match" with a concise-answer
prompt for strictness, and review a sample of items by hand before quoting accuracy.
"""
from __future__ import annotations

import re
from fractions import Fraction

_NUM = re.compile(r"(?<![\w.])-?\d+\s*/\s*\d+(?!\d)|-?\d+(?:\.\d+)?(?:e-?\d+)?", re.IGNORECASE)
_VERDICT = re.compile(r"\b(yes|no|true|false)\b", re.IGNORECASE)
_NUMERIC_GOLD = re.compile(r"^[\s\[\]\(\),.\-+/\d]+(?:\s*[a-z%°/]+(?:\s+[a-z]+)?)?$", re.IGNORECASE)


def clean(text: str) -> str:
    """Remove LaTeX and markdown decoration so numbers and words can be read."""
    t = text or ""
    t = re.sub(r"\\boxed\{([^{}]*)\}", r" \1 ", t)
    t = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r" \1/\2 ", t)
    t = re.sub(r"\\text\{([^{}]*)\}", r" \1 ", t)
    t = t.replace("\\times", " * ").replace("\\cdot", " * ").replace("\\div", " / ")
    t = re.sub(r"\\[()\[\]]|\$\$|\$", " ", t)
    t = re.sub(r"\\[a-zA-Z]+", " ", t)
    t = t.replace("×", " * ").replace("÷", " / ").replace("−", "-").replace("–", "-").replace("→", " ")
    t = re.sub(r"[*`_]{1,3}", " ", t) if "`" in t or "**" in t else t
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)            # 1,024 -> 1024 (but not "2, 3")
    t = re.sub(r"[{}]", " ", t)
    return t


def _values(text: str) -> list[Fraction]:
    out: list[Fraction] = []
    for m in _NUM.finditer(clean(text)):
        s = m.group(0).replace(" ", "")
        try:
            out.append(Fraction(s) if "/" in s else Fraction(s))
        except (ValueError, ZeroDivisionError):
            continue
    return out


def _last_line(text: str) -> str:
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _is_numeric_gold(gold: str) -> bool:
    g = gold.strip()
    if re.match(r"^o\s*\(", g, re.IGNORECASE):           # complexities such as O(n log n) are text
        return False
    return bool(_values(g)) and bool(_NUMERIC_GOLD.match(clean(g).strip()))


def _numeric(pred: str, gold: str) -> bool:
    g = _values(gold)
    p = _values(pred)
    if not g or not p:
        return False
    if len(p) >= len(g) and p[-len(g):] == g:
        return True
    tail = _values(_last_line(pred))
    n = len(g)
    return any(tail[i:i + n] == g for i in range(len(tail) - n + 1)) and len(tail) <= n + 1


def _verdict_of(word: str) -> str:
    return "yes" if word.lower() in ("yes", "true") else "no"


def _boolean(pred: str, gold: str) -> bool:
    want = _verdict_of(gold.strip().strip(".").lower())
    sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", pred.strip()) if s.strip()]
    last = {_verdict_of(w) for w in _VERDICT.findall(sentences[-1])} if sentences else set()
    if len(last) == 1:
        return last == {want}
    first = _VERDICT.search(pred)
    return bool(first) and _verdict_of(first.group(0)) == want


def _stem(w: str) -> str:
    if w.endswith(("sses", "xes", "ches", "shes")) and len(w) > 5:
        return w[:-2]
    for suf in ("ing", "ed", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf) and not w.endswith("ss"):
            return w[: -len(suf)]
    return w


def _tokens(text: str) -> list[str]:
    t = clean(text).lower().replace("-", "")
    t = re.sub(r"[^\w\s]", " ", t)
    return [_stem(w) for w in t.split() if w not in ("a", "an", "the")]


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", clean(text).lower())


def _subsequence(gold: list[str], pred: list[str], max_gap: int = 2) -> bool:
    for start, tok in enumerate(pred):
        if tok != gold[0]:
            continue
        pos, ok = start, True
        for g in gold[1:]:
            window = pred[pos + 1: pos + 2 + max_gap]
            if g not in window:
                ok = False
                break
            pos = pos + 1 + window.index(g)
        if ok:
            return True
    return False


def _contains(pred: str, gold: str) -> bool:
    g_tokens = _tokens(gold)
    if g_tokens and re.search(r"\w", gold):
        return _subsequence(g_tokens, _tokens(pred)) if len(g_tokens) <= 8 else " ".join(g_tokens) in " ".join(_tokens(pred))
    gc = _compact(gold)                                   # pure symbols such as "->"
    return bool(gc) and gc in _compact(pred)


def _symbolic(pred: str, gold: str) -> bool:
    """Gold such as O(n log n), [1, 2, 3] or [(1, 'a'), (2, 'b')]: compare with whitespace and quotes removed."""
    def norm(s: str) -> str:
        return re.sub(r"[\s'\"]+", "", clean(s).lower())

    g = norm(gold)
    if re.match(r"^o\(", g):
        # whitespace may appear anywhere inside the expression; it must not be glued to a longer word before it
        pat = r"(?<![\w(])" + r"\s*".join(re.escape(ch) for ch in g)
        return re.search(pat, clean(pred).lower()) is not None
    return g in norm(pred)


_CHOICE_GOLD = re.compile(r"^\(?([A-Ga-g])\)?$")
_CHOICE_SAID = re.compile(
    r"(?:answer|option|choice)\s*(?:is|:|=)?\s*\**\(?([A-Ga-g])\)?(?![A-Za-z])", re.IGNORECASE)
_CHOICE_START = re.compile(r"^\W{0,3}\(?([A-Ga-g])(?:\)|\.|:|,|\s|$)")


def _choice(pred: str, gold: str) -> bool:
    """Multiple choice: compare the letter the reply picks, not any letter it contains."""
    want = _CHOICE_GOLD.match(gold.strip()).group(1).upper()
    said = _CHOICE_SAID.findall(pred)
    if said:
        return said[-1].upper() == want
    m = _CHOICE_START.match(pred.strip())
    return bool(m) and m.group(1).upper() == want and (m.group(1).isupper() or len(pred.strip()) <= 3)


def judge(pred: str | None, gold: str | None) -> tuple[bool, str] | None:
    """(is_correct, method) or None when there is nothing to compare."""
    if pred is None or gold is None or not gold.strip():
        return None
    if not pred.strip():
        return False, "empty"
    g, p = gold.strip(), pred.strip()
    if re.sub(r"\W+", "", g.lower()) == re.sub(r"\W+", "", p.lower()):
        return True, "exact"
    if _CHOICE_GOLD.match(g):
        return _choice(p, g), "choice"
    if re.fullmatch(r"(yes|no|true|false)\.?", g, re.IGNORECASE):
        return _boolean(p, g), "boolean"
    if _is_numeric_gold(g):
        return _numeric(p, g), "numeric"
    if re.match(r"^\s*o\s*\(", g, re.IGNORECASE):
        return _symbolic(p, g), "symbolic"
    if re.match(r"^\s*[\[\(].*['\"a-z]", g, re.IGNORECASE) or "->" in g:
        return _symbolic(p, g) or _contains(p, g), "symbolic"
    return _contains(p, g), "contains"


def is_correct_lenient(pred: str | None, gold: str | None) -> bool:
    r = judge(pred, gold)
    return bool(r and r[0])
