"""Password recovery by emailed code: request, confirm, limits and what must never leak."""
import httpx
import pytest

from app.api import auth as auth_api
from app.core.config import get_settings
from app.db import session as dbs
from app.services import auth as authsvc
from tests.fakes import CSRF, PASSWORD, register

NEW = "a-brand-new-passphrase-42"


@pytest.fixture
async def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1000")
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    monkeypatch.setenv("RESET_OTP_SECRET", "x" * 40)
    monkeypatch.setenv("SMTP_HOST", "smtp.invalid")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.com")
    get_settings.cache_clear()
    dbs.reset_engine()
    authsvc.THROTTLE._fails.clear()
    for t in (auth_api.RESET_REQUEST_THROTTLE, auth_api.RESET_REQUEST_IP_THROTTLE, auth_api.RESET_VERIFY_THROTTLE):
        t._fails.clear()
    sent: list[tuple[str, str]] = []

    async def fake_send(to_email, otp):
        sent.append((to_email, otp))

    monkeypatch.setattr(auth_api, "send_password_reset_email", fake_send)
    from app.main import create_app
    app = create_app()
    async with app.router.lifespan_context(app):
        yield app, sent
    get_settings.cache_clear()


def client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers=CSRF)


async def ask(c, email="me@example.com"):
    return await c.post("/api/auth/password-reset/request", json={"email": email})


async def confirm(c, otp, email="me@example.com", pw=NEW):
    return await c.post("/api/auth/password-reset/confirm", json={"email": email, "otp": otp, "new_password": pw})


async def test_full_reset_flow_changes_password_and_ends_sessions(env):
    app, sent = env
    async with client(app) as c, client(app) as other:
        await register(c, "me@example.com")
        await other.post("/api/auth/login", json={"email": "me@example.com", "password": PASSWORD})
        assert (await other.get("/api/auth/me")).status_code == 200
        assert (await ask(c)).status_code == 200
        assert len(sent) == 1 and sent[0][0] == "me@example.com" and len(sent[0][1]) == 6
        assert (await confirm(c, sent[0][1])).status_code == 200
        assert (await other.get("/api/auth/me")).status_code == 401  # old sessions are gone
        assert (await c.post("/api/auth/login", json={"email": "me@example.com", "password": PASSWORD})).status_code == 401
        assert (await c.post("/api/auth/login", json={"email": "me@example.com", "password": NEW})).status_code == 200


async def test_response_is_identical_for_unknown_email_and_sends_nothing(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "me@example.com")
        known = await ask(c, "me@example.com")
        unknown = await ask(c, "ghost@example.com")
        assert known.status_code == unknown.status_code == 200 and known.json() == unknown.json()
        assert [s[0] for s in sent] == ["me@example.com"]


async def test_code_works_once_and_a_new_request_replaces_the_old_code(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "me@example.com")
        await ask(c)
        first = sent[-1][1]
        await ask(c)
        second = sent[-1][1]
        if first != second:
            assert (await confirm(c, first)).status_code == 400
        assert (await confirm(c, second)).status_code == 200
        assert (await confirm(c, second, pw="another-long-passphrase-7")).status_code == 400  # used


async def test_wrong_code_is_rejected_and_locks_after_five_attempts(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "me@example.com")
        await ask(c)
        good = sent[-1][1]
        bad = "000000" if good != "000000" else "111111"
        for _ in range(5):
            assert (await confirm(c, bad)).status_code == 400
        # even the right code no longer works: the code is burned and the address is throttled
        assert (await confirm(c, good)).status_code in (400, 429)
        assert (await c.post("/api/auth/login", json={"email": "me@example.com", "password": PASSWORD})).status_code == 200


async def test_expired_code_is_rejected(env, monkeypatch):
    app, sent = env
    monkeypatch.setenv("RESET_OTP_TTL_MINUTES", "0")
    get_settings.cache_clear()
    async with client(app) as c:
        await register(c, "me@example.com")
        await ask(c)
        assert (await confirm(c, sent[-1][1])).status_code == 400


async def test_weak_new_password_is_refused_and_code_still_usable(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "me@example.com")
        await ask(c)
        assert (await confirm(c, sent[-1][1], pw="short")).status_code == 422
        assert (await confirm(c, sent[-1][1])).status_code == 200


async def test_request_limit_is_per_email_not_per_server(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "a@example.com")
        await register(c, "b@example.com")
        for _ in range(3):
            assert (await ask(c, "a@example.com")).status_code == 200
        assert (await ask(c, "a@example.com")).status_code == 429
        assert (await ask(c, "b@example.com")).status_code == 200  # others are not locked out


async def test_otp_is_stored_hashed_and_bound_to_the_account(env):
    app, sent = env
    async with client(app) as c:
        await register(c, "me@example.com")
        await ask(c)
        otp = sent[-1][1]
        from sqlalchemy import select

        from app.db import models as m
        async with dbs.session_scope() as s:
            row = (await s.execute(select(m.PasswordResetCode))).scalars().one()
            assert otp not in row.code_hash and len(row.code_hash) == 64
            assert row.code_hash == auth_api._otp_hash(row.user_id, otp)
            assert row.code_hash != auth_api._otp_hash("some-other-user", otp)


async def test_recovery_reports_not_configured_and_is_advertised_accordingly(env, monkeypatch):
    app, _ = env
    async with client(app) as c:
        assert (await c.get("/api/auth/config")).json()["password_recovery"] is True
        monkeypatch.delenv("SMTP_HOST")
        get_settings.cache_clear()
        assert (await c.get("/api/auth/config")).json()["password_recovery"] is False
        assert (await ask(c)).status_code == 503
