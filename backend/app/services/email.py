"""Password-reset email. Sends through Resend (HTTPS API) when RESEND_API_KEY is set, otherwise through SMTP."""
import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

logger = logging.getLogger("aimo.email")
RESEND_URL = "https://api.resend.com/emails"


class EmailError(Exception):
    """Delivery failed. The message is safe to log: it never contains the code or any key."""


def _parts(otp: str) -> tuple[str, str, str]:
    s = get_settings()
    subject = f"{otp} is your {s.mail_from_name or s.smtp_from_name} password reset code"
    text = (
        "Hello,\n\nWe received a request to reset your password.\n\n"
        f"Your verification code is: {otp}\n\n"
        f"It expires in {s.reset_otp_ttl_minutes} minutes and works once.\n\n"
        "If you did not ask for this, ignore this email; your password has not changed.\n"
        "Never share this code with anyone.\n"
    )
    body = (
        '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;color:#111">'
        "<p>We received a request to reset your password.</p>"
        '<p style="margin:24px 0 8px">Your verification code is</p>'
        f'<p style="font-size:32px;letter-spacing:8px;font-weight:bold;margin:0">{html.escape(otp)}</p>'
        f'<p style="margin-top:24px;color:#555">It expires in {s.reset_otp_ttl_minutes} minutes and works once. '
        "If you did not ask for this, ignore this email; your password has not changed.</p>"
        '<p style="color:#555">Never share this code with anyone.</p></div>'
    )
    return subject, text, body


def _sender() -> str:
    s = get_settings()
    name = s.mail_from_name or s.smtp_from_name
    return f"{name} <{s.mail_from}>"


async def _send_resend(to_email: str, otp: str) -> None:
    s = get_settings()
    subject, text, body = _parts(otp)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                RESEND_URL,
                headers={"Authorization": f"Bearer {s.resend_api_key.get_secret_value()}"},
                json={"from": _sender(), "to": [to_email], "subject": subject, "text": text, "html": body},
            )
    except httpx.HTTPError as e:
        raise EmailError(f"Resend could not be reached ({type(e).__name__})") from None
    if r.status_code >= 400:
        hint = ""
        if r.status_code == 403:
            hint = (" Resend only delivers from its test address to your own account email; "
                    "verify a domain and use it in MAIL_FROM_EMAIL to email other people.")
        elif r.status_code in (401,):
            hint = " Check RESEND_API_KEY."
        elif r.status_code == 429:
            hint = " Daily or per-second sending limit reached."
        raise EmailError(f"Resend refused the email (HTTP {r.status_code}).{hint}")


def _send_smtp_sync(to_email: str, otp: str) -> None:
    s = get_settings()
    subject, text, body = _parts(otp)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, _sender(), to_email
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    try:
        if s.smtp_use_ssl:
            server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15)
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
        with server:
            if not s.smtp_use_ssl:
                server.ehlo()
                if s.smtp_starttls:
                    server.starttls()
                    server.ehlo()
            if s.smtp_username and s.smtp_password:
                server.login(s.smtp_username, s.smtp_password.get_secret_value())
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise EmailError(f"SMTP delivery failed ({type(e).__name__})") from None


async def send_password_reset_email(to_email: str, otp: str) -> None:
    if get_settings().resend_api_key:
        await _send_resend(to_email, otp)
    else:
        await asyncio.to_thread(_send_smtp_sync, to_email, otp)
