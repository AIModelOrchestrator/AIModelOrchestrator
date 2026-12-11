"""Ollama adapters: a locally running instance, and Ollama Cloud (hosted, API key, nothing to install)."""
import json
from collections.abc import AsyncIterator

import httpx

from app.providers._http import error_from_exception, error_from_status
from app.providers.base import (
    CallStatus,
    GenerateRequest,
    HealthStatus,
    Provider,
    ProviderError,
    ProviderModel,
    StreamChunk,
    Usage,
)

CLOUD_URL = "https://ollama.com"


class OllamaProvider(Provider):
    name = "ollama"
    default_timeout = 300.0  # local inference can be slow on CPU
    _path = "/api/generate"  # the cloud subclass uses /api/chat
    _local = True

    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None):
        self._base = base_url.rstrip("/")
        self._client = client

    def is_configured(self) -> bool:
        return bool(self._base)

    def _http(self) -> httpx.AsyncClient:
        return self._client or httpx.AsyncClient(timeout=self.default_timeout)

    def _headers(self) -> dict[str, str]:
        return {}

    @staticmethod
    def _text(data: dict) -> str:
        return data.get("response", "")

    def _status_error(self, status: int, body: str, model: str) -> ProviderError:
        if status == 404:
            return ProviderError(CallStatus.ERROR, f"ollama: model '{model}' is not installed")
        return error_from_status(self.name, status, body)

    def _payload(self, req: GenerateRequest, stream: bool) -> dict:
        body: dict = {"model": req.model, "prompt": req.prompt, "stream": stream}
        if req.system:
            body["system"] = req.system
        if req.images:
            body["images"] = [i.data for i in req.images]
        options = {}
        if req.temperature is not None:
            options["temperature"] = req.temperature
        if req.max_output_tokens:
            options["num_predict"] = req.max_output_tokens
        if options:
            body["options"] = options
        return body

    @staticmethod
    def _usage(data: dict) -> Usage:
        return Usage(data.get("prompt_eval_count"), data.get("eval_count"))

    async def _generate_once(self, req: GenerateRequest) -> tuple[str, Usage]:
        client = self._http()
        try:
            resp = await client.post(f"{self._base}{self._path}", headers=self._headers(),
                                     json=self._payload(req, False))
        except httpx.HTTPError as e:
            raise self._unavailable(e) from e
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code != 200:
            raise self._status_error(resp.status_code, resp.text, req.model)
        data = resp.json()
        return self._text(data), self._usage(data)

    def _unavailable(self, e: Exception) -> ProviderError:
        err = error_from_exception(self.name, e)
        if err.status == CallStatus.UNAVAILABLE:
            return ProviderError(
                CallStatus.UNAVAILABLE,
                f"Ollama is not reachable at {self._base}. Is it running (`ollama serve`)?",
            )
        return err

    async def stream(self, req: GenerateRequest) -> AsyncIterator[StreamChunk]:
        client = self._http()
        usage: Usage | None = None
        try:
            async with client.stream("POST", f"{self._base}{self._path}", headers=self._headers(),
                                     json=self._payload(req, True)) as resp:
                if resp.status_code != 200:
                    raise self._status_error(resp.status_code,
                                             (await resp.aread()).decode(errors="ignore"), req.model)
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if self._text(data):
                        yield StreamChunk(text=self._text(data))
                    if data.get("done"):
                        usage = self._usage(data)
        except httpx.HTTPError as e:
            raise self._unavailable(e) from e
        finally:
            if self._client is None:
                await client.aclose()
        yield StreamChunk(usage=usage, done=True)

    async def list_models(self) -> list[ProviderModel]:
        client = self._http()
        try:
            resp = await client.get(f"{self._base}/api/tags", headers=self._headers())
        except httpx.HTTPError as e:
            raise self._unavailable(e) from e
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code != 200:
            raise error_from_status(self.name, resp.status_code, resp.text)
        return [
            ProviderModel(self.name, m["name"], m["name"], None, is_local=self._local)
            for m in resp.json().get("models", [])
        ]

    async def health_check(self) -> HealthStatus:
        try:
            models = await self.list_models()
        except ProviderError as e:
            return HealthStatus(self.name, True, False, e.message)
        return HealthStatus(self.name, True, True, f"reachable, {len(models)} model(s) installed")


class OllamaCloudProvider(OllamaProvider):
    """Ollama's hosted API (https://ollama.com/api): same wire format, Bearer key, no local install.

    Differences from the local adapter: /api/chat (the documented cloud generation endpoint), an
    Authorization header, models are not local (so cost is not reported as "no provider charge"), and
    key validation uses /api/usage because /api/tags is public and would accept any key.
    """

    name = "ollama_cloud"
    default_timeout = 120.0
    _path = "/api/chat"
    _local = False

    def __init__(self, api_key: str | None, base_url: str = CLOUD_URL,
                 client: httpx.AsyncClient | None = None):
        super().__init__(base_url, client)
        self._key = api_key

    def is_configured(self) -> bool:
        return bool(self._key) and bool(self._base)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"}

    def _payload(self, req: GenerateRequest, stream: bool) -> dict:
        messages = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        user: dict = {"role": "user", "content": req.prompt}
        if req.images:
            user["images"] = [i.data for i in req.images]
        messages.append(user)
        body: dict = {"model": req.model, "messages": messages, "stream": stream}
        options = {}
        if req.temperature is not None:
            options["temperature"] = req.temperature
        if req.max_output_tokens:
            options["num_predict"] = req.max_output_tokens
        if options:
            body["options"] = options
        return body

    @staticmethod
    def _text(data: dict) -> str:
        return (data.get("message") or {}).get("content") or ""

    def _status_error(self, status: int, body: str, model: str) -> ProviderError:
        if status == 404:
            return ProviderError(CallStatus.ERROR, f"ollama_cloud: model '{model}' is not available on Ollama Cloud")
        if status in (402, 403):
            # Not necessarily a bad key: the free plan only covers some models and a limited amount of usage.
            return ProviderError(CallStatus.ERROR, f"ollama_cloud: request refused (HTTP {status}). Your plan may not "
                                 "include this model, or the free usage is used up. Try a smaller model or wait.")
        return error_from_status(self.name, status, body)

    def _unavailable(self, e: Exception) -> ProviderError:
        err = error_from_exception(self.name, e)
        if err.status == CallStatus.UNAVAILABLE:
            return ProviderError(CallStatus.UNAVAILABLE, f"Ollama Cloud is not reachable at {self._base}.")
        return err

    async def health_check(self) -> HealthStatus:
        if not self.is_configured():
            return HealthStatus(self.name, False, None, "No API key added yet")
        client = self._http()
        try:
            resp = await client.get(f"{self._base}/api/usage", headers=self._headers(),
                                    params={"range": "24h"})
        except httpx.HTTPError as e:
            return HealthStatus(self.name, True, False, self._unavailable(e).message)
        finally:
            if self._client is None:
                await client.aclose()
        if resp.status_code == 200:
            return HealthStatus(self.name, True, True, "key accepted")
        if resp.status_code in (404, 405):
            # The usage endpoint is missing: fall back to listing models, which cannot check the key.
            try:
                n = len(await self.list_models())
            except ProviderError as e:
                return HealthStatus(self.name, True, False, e.message)
            return HealthStatus(self.name, True, True, f"reachable, {n} model(s); key could not be verified")
        return HealthStatus(self.name, True, False, error_from_status(self.name, resp.status_code, resp.text).message)