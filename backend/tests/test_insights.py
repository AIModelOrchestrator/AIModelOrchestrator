"""Model facts shown to help people choose tiers: derived from names, labelled as such."""
import pytest

from app.registry.insights import access, describe, family, parameters_b, size_class


@pytest.mark.parametrize("mid,expected", [
    ("openai/gpt-oss-120b", 120), ("gpt-oss:20b-cloud", 20), ("qwen3-coder:480b-cloud", 480),
    ("google/gemma-4-26b-a4b-it:free", 26), ("gemini-3.5-flash-lite", None), ("llama-3.1-8b-instant", 8),
    ("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", 30),
])
def test_parameters_ignore_active_expert_size(mid, expected):
    assert parameters_b(mid) == expected


def test_openrouter_free_suffix_is_free_and_other_openrouter_models_are_paid():
    assert access("openrouter", "google/gemma-4-31b-it:free", False, None)[0] == "free"
    assert access("openrouter", "anthropic/claude-x", False, None)[0] == "paid"


def test_local_ollama_is_free_and_paid_only_providers_are_paid():
    assert access("ollama", "llama3.2", True, None)[0] == "free"
    for p in ("openai", "anthropic", "mistral", "deepseek", "xai", "together"):
        assert access(p, "any", False, None)[0] == "paid"


def test_free_tier_hints_are_labelled_and_unknown_models_stay_unknown():
    kind, why = access("groq", "openai/gpt-oss-20b", False, None)
    assert kind == "free_tier" and "third-party" in why
    assert access("groq", "some-new-model", False, None)[0] == "unknown"


def test_user_entered_price_wins():
    assert access("groq", "openai/gpt-oss-20b", False, {"input_per_mtok": 0, "output_per_mtok": 0})[0] == "free"
    assert access("openrouter", "x:free", False, {"input_per_mtok": 1, "output_per_mtok": 2})[0] == "paid"


@pytest.mark.parametrize("mid,cls", [
    ("gemini-3.5-flash-lite", "small"), ("openai/gpt-oss-20b", "small"), ("openai/gpt-oss-120b", "large"),
    ("gemini-4-hydrogen", "large"), ("llama-3.3-70b-versatile", "medium"), ("mystery-model", "unknown"),
])
def test_size_class_from_name(mid, cls):
    assert size_class(mid) == cls


def test_describe_flags_reasoning_and_roles():
    d = describe("groq", "openai/gpt-oss-120b", False, None)
    assert d["likely_reasoning"] and d["suggested_role"] == "strong" and d["family"] == "OpenAI open"
    assert describe("gemini", "gemini-3.5-flash-lite", False, None)["suggested_role"] == "cheap"
    assert family("ministral-3:8b-cloud") == "Mistral"
