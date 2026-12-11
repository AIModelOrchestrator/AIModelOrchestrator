"""Ollama Cloud adapter and the Groq model filter (HTTP mocked; the real services were not contacted)."""
import httpx
import respx

from app.providers.base import CallStatus, GenerateRequest, ImageInput
from app.providers.capabilities import image_support
from app.providers.groq import is_chat_model
from app.providers.ollama import OllamaCloudProvider

CLOUD = "https://ollama.com"


def req(**kw):
    return GenerateRequest(model="gpt-oss:120b", prompt="hi", **kw)


@respx.mock
async def test_cloud_generate_sends_bearer_key_and_reads_chat_reply():
    route = respx.post(f"{CLOUD}/api/chat").mock(return_value=httpx.Response(200, json={
        "message": {"content": "hello"}, "prompt_eval_count": 4, "eval_count": 6, "done": True}))
    r = await OllamaCloudProvider("sekret-key").generate(req())
    assert r.ok and r.text == "hello"
    assert route.calls[0].request.headers["authorization"] == "Bearer sekret-key"
    assert (r.usage.input_tokens, r.usage.output_tokens) == (4, 6)


def test_cloud_payload_uses_messages_and_images():
    p = OllamaCloudProvider("k")._payload(
        req(system="be brief", images=[ImageInput("image/png", "QUJD")], temperature=0.2, max_output_tokens=50), False)
    assert [m["role"] for m in p["messages"]] == ["system", "user"]
    assert p["messages"][-1]["images"] == ["QUJD"]
    assert p["options"] == {"temperature": 0.2, "num_predict": 50}


def test_cloud_without_key_is_not_configured():
    assert not OllamaCloudProvider(None).is_configured()
    assert OllamaCloudProvider("k").is_configured()


@respx.mock
async def test_cloud_plan_refusal_is_explained_and_never_echoes_the_key():
    respx.post(f"{CLOUD}/api/chat").mock(return_value=httpx.Response(403, text="forbidden sekret-key"))
    r = await OllamaCloudProvider("sekret-key").generate(req())
    assert r.status == CallStatus.ERROR and "plan" in r.error.lower() and "sekret-key" not in r.error


@respx.mock
async def test_cloud_models_are_not_marked_local_and_health_checks_the_key():
    respx.get(f"{CLOUD}/api/tags").mock(return_value=httpx.Response(200, json={"models": [{"name": "gpt-oss:120b"}]}))
    models = await OllamaCloudProvider("k").list_models()
    assert models[0].is_local is False
    respx.get(f"{CLOUD}/api/usage").mock(return_value=httpx.Response(401, text="no"))
    h = await OllamaCloudProvider("bad").health_check()
    assert h.configured and h.reachable is False


def test_cloud_image_support_matches_local_rules():
    assert image_support("ollama_cloud", "gemma3:27b") == "yes"
    assert image_support("ollama_cloud", "gpt-oss:120b") == "unknown"


def test_groq_filter_drops_speech_and_guard_models_only():
    for mid in ("whisper-large-v3", "playai-tts", "canopylabs/orpheus-v1", "meta-llama/llama-guard-4-12b"):
        assert not is_chat_model(mid)
    for mid in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile"):
        assert is_chat_model(mid)
