"""Plain-language facts about a model, to help a person choose tiers.

Everything here is derived from the model's id and what the provider or the user told us. It is NOT a benchmark:
sizes and "likely reasoning" come from the name, and the free-tier hints come from third-party pages read in
December 2026 and may be out of date. The interface labels each fact accordingly.
"""
from __future__ import annotations

import re

# Providers that only sell access. (A model can still be free if the user entered a zero price.)
PAID_PROVIDERS = {"openai", "anthropic", "mistral", "deepseek", "xai", "together"}

# Reported free-tier models, as of December 2026, from third-party pages (not the providers' own docs).
FREE_TIER_HINTS: dict[str, tuple[str, ...]] = {
    "groq": ("gpt-oss-120b", "gpt-oss-20b", "qwen"),
    "gemini": ("flash", "gemma", "hydrogen"),
    "ollama_cloud": (":cloud", "-cloud"),
}

# (substring, label) checked in order; the first match names the model family, used to spot look-alike tiers.
FAMILIES: tuple[tuple[str, str], ...] = (
    ("gpt-oss", "OpenAI open"), ("gemini", "Google Gemini"), ("gemma", "Google Gemma"), ("claude", "Anthropic Claude"),
    ("gpt-", "OpenAI GPT"), ("llama", "Meta Llama"), ("qwen", "Alibaba Qwen"), ("ministral", "Mistral"),
    ("mistral", "Mistral"), ("devstral", "Mistral"), ("deepseek", "DeepSeek"), ("nemotron", "NVIDIA Nemotron"),
    ("glm", "Zhipu GLM"), ("kimi", "Moonshot Kimi"), ("minimax", "MiniMax"), ("grok", "xAI Grok"),
    ("phi", "Microsoft Phi"), ("command", "Cohere"), ("cogito", "Deep Cogito"),
)

REASONING = ("gpt-oss", "deepseek-r1", "-r1", "qwq", "thinking", "reason", "/o1", "/o3", "/o4", "o1-", "o3-", "o4-")
SMALL = ("lite", "nano", "mini", "small", "haiku", "instant", "tiny", "-1b", "-3b")
LARGE = ("pro", "ultra", "opus", "large", "max", "hydrogen", "405b", "sonnet")

NOTES: dict[tuple[str, str], str] = {
    ("groq", "llama-3.3-70b-versatile"): "Reported shut down for free use in August 2026.",
    ("groq", "llama-3.1-8b-instant"): "Reported shut down for free use in August 2026.",
    ("gemini", "gemini-2.5-flash"): "Reported as deprecated.",
}

_SIZE = re.compile(r"(?<![a-z\d.])(\d+(?:\.\d+)?)b(?![a-z])")


def parameters_b(model_id: str) -> float | None:
    """Largest 'NNb' in the id (total parameters, in billions). Mixture-of-experts 'aNb' (active) is ignored."""
    sizes = [float(x) for x in _SIZE.findall(model_id.lower().replace("-a", "-x").replace(":", "-"))]
    return max(sizes) if sizes else None


def family(model_id: str) -> str | None:
    mid = model_id.lower()
    return next((label for token, label in FAMILIES if token in mid), None)


def access(provider: str, model_id: str, is_local: bool, price: dict | None) -> tuple[str, str]:
    """('free' | 'free_tier' | 'paid' | 'unknown', short explanation)."""
    mid = model_id.lower()
    if price is not None:
        if price["input_per_mtok"] == 0 and price["output_per_mtok"] == 0:
            return "free", "You entered a price of zero."
        return "paid", "You entered a price for it."
    if provider == "ollama" or is_local:
        return "free", "Runs on your own computer."
    if provider == "openrouter":
        if mid.endswith(":free"):
            return "free", "OpenRouter free model (small daily limits unless you add credit)."
        return "paid", "OpenRouter charges for models without :free."
    if provider in PAID_PROVIDERS:
        return "paid", "This provider has no standing free tier."
    if any(token in mid for token in FREE_TIER_HINTS.get(provider, ())):
        return "free_tier", "Reported to have a free tier with usage limits (third-party sources, Dec 2026). Check the provider."
    return "unknown", "We could not tell whether this model is free."


def size_class(model_id: str) -> str:
    """'small' | 'medium' | 'large' | 'unknown', from the name only."""
    mid = model_id.lower()
    b = parameters_b(mid)
    if any(t in mid for t in LARGE) or (b is not None and b >= 100):
        return "large"
    if any(t in mid for t in SMALL) or (b is not None and b <= 35):
        return "small"
    if b is not None:
        return "medium"
    return "medium" if "flash" in mid else "unknown"


def describe(provider: str, model_id: str, is_local: bool, price: dict | None) -> dict:
    acc, why = access(provider, model_id, is_local, price)
    mid = model_id.lower()
    size = size_class(model_id)
    reasoning = any(t in mid for t in REASONING)
    return {
        "access": acc,
        "access_note": why,
        "size_class": size,
        "parameters_b": parameters_b(model_id),
        "family": family(model_id),
        "likely_reasoning": reasoning,
        "note": NOTES.get((provider, model_id)),
        "suggested_role": "strong" if size == "large" else "cheap" if size in ("small", "medium") else None,
    }
