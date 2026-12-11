import asyncio

import httpx
import pytest

from app.core.config import get_settings
from app.services import email as mail


def _env(monkeypatch, **kv):
    for k, v in kv.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


class _Client:
    status = 200
    seen: dict = {}

    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def post(self, url, headers=None, json=None):
        _Client.seen = {"url": url, "headers": headers, "json": json}
        return httpx.Response(_Client.status, json={})


def test_resend_used_when_key_set(monkeypatch):
    _env(monkeypatch, RESEND_API_KEY="re_test", MAIL_FROM_EMAIL="a@b.com", RESET_OTP_SECRET="x" * 32)
    monkeypatch.setattr(mail.httpx, "AsyncClient", _Client)
    _Client.status = 200
    asyncio.run(mail.send_password_reset_email("u@x.com", "123456"))
    assert _Client.seen["url"] == mail.RESEND_URL
    assert _Client.seen["headers"]["Authorization"] == "Bearer re_test"
    assert _Client.seen["json"]["to"] == ["u@x.com"] and "123456" in _Client.seen["json"]["html"]
    assert get_settings().recovery_configured


def test_resend_403_error_has_no_secrets(monkeypatch):
    _env(monkeypatch, RESEND_API_KEY="re_secret", MAIL_FROM_EMAIL="a@b.com")
    monkeypatch.setattr(mail.httpx, "AsyncClient", _Client)
    _Client.status = 403
    with pytest.raises(mail.EmailError) as e:
        asyncio.run(mail.send_password_reset_email("u@x.com", "654321"))
    msg = str(e.value)
    assert "403" in msg and "verify a domain" in msg
    assert "re_secret" not in msg and "654321" not in msg and "u@x.com" not in msg


def test_recovery_flag_needs_sender(monkeypatch):
    _env(monkeypatch, RESEND_API_KEY="re_test", RESET_OTP_SECRET="x" * 32)
    monkeypatch.delenv("MAIL_FROM_EMAIL", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    get_settings.cache_clear()
    assert not get_settings().recovery_configured
