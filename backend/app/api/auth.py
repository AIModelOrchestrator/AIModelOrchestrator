
"""Accounts: register, sign in/out, password recovery, change password, delete account."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import shutil
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import COOKIE, current_user
from app.core.config import get_settings
from app.core.timeutil import iso_utc
from app.db import models as m
from app.db.session import get_session
from app.experiments.datasets import user_data_dir
from app.services import auth as svc
from app.services.email import EmailError, send_password_reset_email

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)

# Separate throttles for password recovery. Behind a proxy (Render, Vercel rewrites) every user can share one
# client address, so a code request is limited per email address (3 per 15 minutes) and only loosely per address.
RESET_REQUEST_THROTTLE = svc.LoginThrottle(max_failures=3, window=900)
RESET_REQUEST_IP_THROTTLE = svc.LoginThrottle(max_failures=30, window=900)
RESET_VERIFY_THROTTLE = svc.LoginThrottle(max_failures=5, window=900)

OTP_MAX_ATTEMPTS = 5


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


def _public(u: m.User) -> dict:
    return {"id": u.id, "email": u.email, "created_at": iso_utc(u.created_at)}


def _set_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(
        COOKIE,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        path="/",
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _otp_hash(user_id: str, otp: str) -> str:
    """HMAC hash of the OTP, bound to the account, using the server-side reset secret."""
    secret = get_settings().reset_otp_secret
    if not secret:
        raise HTTPException(503, "Password recovery is not configured")

    key = secret.get_secret_value().encode("utf-8")
    return hmac.new(key, f"{user_id}:{otp}".encode(), hashlib.sha256).hexdigest()


def _utc(value: datetime) -> datetime:
    """SQLite may return naive datetimes even for timezone-aware columns."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


async def _deliver_reset_email(to_email: str, otp: str) -> None:
    try:
        await send_password_reset_email(to_email, otp)
    except Exception as e:
        # Never log the code or the address; the user can simply request a new code.
        logger.error("Password reset email was not sent: %s", e if isinstance(e, EmailError) else type(e).__name__)


def _generic_reset_response() -> dict:
    # Same response whether or not the email address exists.
    return {
        "message": "If an account exists with that email, a verification code will be sent."
    }


@router.get("/auth/config")
async def auth_config():
    s = get_settings()
    return {"registration_open": s.allow_registration,
            "password_recovery": s.recovery_configured}


@router.post("/auth/register", status_code=201)
async def register(
    body: Credentials,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    if not get_settings().allow_registration:
        raise HTTPException(403, "Registration is closed on this server")

    email = svc.normalize_email(body.email)

    if not svc.EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")

    if problem := svc.password_problem(body.password):
        raise HTTPException(422, problem)

    if (await session.execute(
        select(m.User.id).where(m.User.email == email)
    )).first():
        raise HTTPException(409, "An account with this email already exists")

    user = m.User(
        email=email,
        password_hash=await svc.hash_password(body.password),
    )
    session.add(user)
    await session.commit()

    token, _ = await svc.create_session(
        session, user.id, get_settings().session_days
    )
    _set_cookie(response, token)
    return _public(user)


@router.post("/auth/login")
async def login(
    body: Credentials,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    email = svc.normalize_email(body.email)
    key = f"{_client_ip(request)}|{email}"

    wait = svc.THROTTLE.retry_after(key)
    if wait:
        raise HTTPException(
            429,
            "Too many failed sign-in attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )

    user = (
        await session.execute(
            select(m.User).where(m.User.email == email)
        )
    ).scalar_one_or_none()

    ok = (
        await svc.verify_password(body.password, user.password_hash)
        if user
        else (await svc.burn_verify(body.password) or False)
    )

    if not user or not ok:
        svc.THROTTLE.fail(key)
        raise HTTPException(401, "Invalid email or password")

    svc.THROTTLE.clear(key)

    token, _ = await svc.create_session(
        session, user.id, get_settings().session_days
    )
    _set_cookie(response, token)
    return _public(user)


# ---------------------------------------------------------
# PASSWORD RESET: REQUEST OTP
# ---------------------------------------------------------

class PasswordResetRequest(BaseModel):
    email: str = Field(max_length=254)


@router.post("/auth/password-reset/request")
async def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    settings = get_settings()

    if not settings.reset_otp_secret:
        raise HTTPException(503, "Password recovery is not configured")

    if not settings.recovery_configured:
        raise HTTPException(503, "Password recovery email is not configured")

    ip = _client_ip(request)
    email = svc.normalize_email(body.email)
    wait = max(RESET_REQUEST_THROTTLE.retry_after(email), RESET_REQUEST_IP_THROTTLE.retry_after(ip))

    if wait:
        raise HTTPException(
            429,
            "Too many password reset requests. Try again later.",
            headers={"Retry-After": str(wait)},
        )

    RESET_REQUEST_THROTTLE.fail(email)
    RESET_REQUEST_IP_THROTTLE.fail(ip)

    if not svc.EMAIL_RE.match(email):
        return _generic_reset_response()

    user = (
        await session.execute(
            select(m.User).where(m.User.email == email)
        )
    ).scalar_one_or_none()

    if not user:
        return _generic_reset_response()

    # Invalidate any previous reset codes for this account.
    await session.execute(
        delete(m.PasswordResetCode).where(
            m.PasswordResetCode.user_id == user.id
        )
    )

    # Generate a cryptographically secure six-digit OTP.
    otp = f"{secrets.randbelow(1_000_000):06d}"

    reset_code = m.PasswordResetCode(
        user_id=user.id,
        code_hash=_otp_hash(user.id, otp),
        expires_at=datetime.now(UTC) + timedelta(
            minutes=settings.reset_otp_ttl_minutes
        ),
        attempts=0,
    )

    session.add(reset_code)
    await session.commit()

    # Send in the background so the response takes the same time whether or not the account exists.
    background.add_task(_deliver_reset_email, user.email, otp)

    return _generic_reset_response()


# ---------------------------------------------------------
# PASSWORD RESET: VERIFY OTP AND SET NEW PASSWORD
# ---------------------------------------------------------

class PasswordResetConfirm(BaseModel):
    email: str = Field(max_length=254)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    new_password: str = Field(max_length=200)


@router.post("/auth/password-reset/confirm")
async def confirm_password_reset(
    body: PasswordResetConfirm,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    email = svc.normalize_email(body.email)
    ip = _client_ip(request)
    key = f"{ip}|{email}"

    wait = RESET_VERIFY_THROTTLE.retry_after(key)
    if wait:
        raise HTTPException(
            429,
            "Too many verification attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )

    if problem := svc.password_problem(body.new_password):
        raise HTTPException(422, problem)

    user = (
        await session.execute(
            select(m.User).where(m.User.email == email)
        )
    ).scalar_one_or_none()

    if not user:
        RESET_VERIFY_THROTTLE.fail(key)
        raise HTTPException(400, "Invalid or expired verification code")

    reset_code = (
        await session.execute(
            select(m.PasswordResetCode)
            .where(m.PasswordResetCode.user_id == user.id)
            .order_by(m.PasswordResetCode.created_at.desc())
        )
    ).scalars().first()

    if not reset_code or reset_code.used_at is not None:
        RESET_VERIFY_THROTTLE.fail(key)
        raise HTTPException(400, "Invalid or expired verification code")

    now = datetime.now(UTC)

    if _utc(reset_code.expires_at) < now:
        reset_code.used_at = now
        await session.commit()
        RESET_VERIFY_THROTTLE.fail(key)
        raise HTTPException(400, "Invalid or expired verification code")

    if reset_code.attempts >= OTP_MAX_ATTEMPTS:
        reset_code.used_at = now
        await session.commit()
        RESET_VERIFY_THROTTLE.fail(key)
        raise HTTPException(400, "Invalid or expired verification code")

    expected_hash = _otp_hash(user.id, body.otp)

    if not hmac.compare_digest(reset_code.code_hash, expected_hash):
        reset_code.attempts += 1

        if reset_code.attempts >= OTP_MAX_ATTEMPTS:
            reset_code.used_at = now

        await session.commit()
        RESET_VERIFY_THROTTLE.fail(key)
        raise HTTPException(400, "Invalid or expired verification code")

    # OTP is valid. Mark it used and update the password.
    reset_code.used_at = now
    user.password_hash = await svc.hash_password(body.new_password)

    await session.commit()

    # Invalidate all existing login sessions after password reset.
    await svc.end_all_sessions(session, user.id)

    RESET_VERIFY_THROTTLE.clear(key)
    RESET_REQUEST_THROTTLE.clear(email)

    return {"message": "Password reset successful. Please sign in again."}


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    await svc.end_session(session, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/me")
async def me(user: m.User = Depends(current_user)):
    return _public(user)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@router.post("/auth/password", status_code=204)
async def change_password(
    body: PasswordChange,
    request: Request,
    user: m.User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if not await svc.verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")

    if problem := svc.password_problem(body.new_password):
        raise HTTPException(422, problem)

    user.password_hash = await svc.hash_password(body.new_password)
    await session.commit()

    await svc.end_all_sessions(
        session,
        user.id,
        except_token=request.cookies.get(COOKIE),
    )


class DeleteAccount(BaseModel):
    password: str = Field(max_length=200)


@router.post("/auth/delete-account", status_code=204)
async def delete_account(
    body: DeleteAccount,
    response: Response,
    user: m.User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Removes the account and everything it owns."""
    if not await svc.verify_password(body.password, user.password_hash):
        raise HTTPException(403, "Password is incorrect")

    uid = user.id

    await session.execute(delete(m.User).where(m.User.id == uid))
    await session.commit()

    shutil.rmtree(user_data_dir(uid), ignore_errors=True)
    response.delete_cookie(COOKIE, path="/")
