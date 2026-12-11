
import asyncio
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings


def _send_email_sync(to_email: str, otp: str):
    settings = get_settings()

    msg = EmailMessage()
    msg["Subject"] = "Your AI Model Orchestrator password reset code"
    msg["From"] = (
        f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    )
    msg["To"] = to_email

    msg.set_content(
        f"""
Hello,

We received a request to reset your AI Model Orchestrator password.

Your verification code is:

{otp}

This code expires in {settings.reset_otp_ttl_minutes} minutes.

If you did not request this reset, you can ignore this email.

Never share this code with anyone.

AI Model Orchestrator Team
"""
    )

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=15
        ) as server:
            if settings.smtp_username and settings.smtp_password:
                server.login(
                    settings.smtp_username,
                    settings.smtp_password.get_secret_value()
                )
            server.send_message(msg)
    else:
        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=15
        ) as server:
            server.ehlo()

            if settings.smtp_starttls:
                server.starttls()
                server.ehlo()

            if settings.smtp_username and settings.smtp_password:
                server.login(
                    settings.smtp_username,
                    settings.smtp_password.get_secret_value()
                )

            server.send_message(msg)


async def send_password_reset_email(to_email: str, otp: str):
    await asyncio.to_thread(_send_email_sync, to_email, otp)
