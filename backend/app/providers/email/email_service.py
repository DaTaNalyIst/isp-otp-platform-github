"""
Email Provider Abstraction Layer.

BaseEmailProvider (ABC)
  ├── SMTPProvider
  ├── AmazonSESProvider
  ├── SendGridProvider
  └── MailgunProvider
"""
from __future__ import annotations

import abc
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any

from app.core.config import settings
from app.core.exceptions import EmailProviderError

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# DATA TRANSFER OBJECTS
# ──────────────────────────────────────────────────────────────

@dataclass
class EmailMessage:
    to: str
    subject: str
    html_body: str
    text_body: Optional[str] = None
    from_address: Optional[str] = None
    from_name: Optional[str] = None
    reply_to: Optional[str] = None
    cc: list = field(default_factory=list)
    bcc: list = field(default_factory=list)
    headers: Dict[str, str] = field(default_factory=dict)
    template_name: Optional[str] = None


@dataclass
class EmailResult:
    success: bool
    provider: str
    message_id: Optional[str] = None
    provider_status: Optional[str] = None
    error: Optional[str] = None


# ──────────────────────────────────────────────────────────────
# BASE PROVIDER
# ──────────────────────────────────────────────────────────────

class BaseEmailProvider(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    async def send(self, message: EmailMessage) -> EmailResult: ...

    @abc.abstractmethod
    async def health_check(self) -> bool: ...

    def _default_from(self) -> tuple[str, str]:
        return settings.EMAIL_FROM_ADDRESS, settings.EMAIL_FROM_NAME


# ──────────────────────────────────────────────────────────────
# SMTP PROVIDER
# ──────────────────────────────────────────────────────────────

class SMTPProvider(BaseEmailProvider):
    name = "smtp"

    async def send(self, message: EmailMessage) -> EmailResult:
        import aiosmtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        msg = MIMEMultipart("alternative")
        from_addr, from_name = self._default_from()
        msg["From"] = f"{message.from_name or from_name} <{message.from_address or from_addr}>"
        msg["To"] = message.to
        msg["Subject"] = message.subject
        for k, v in message.headers.items():
            msg[k] = v

        if message.text_body:
            msg.attach(MIMEText(message.text_body, "plain"))
        msg.attach(MIMEText(message.html_body, "html"))

        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USERNAME,
                password=settings.SMTP_PASSWORD,
                use_tls=settings.SMTP_TLS,
            )
            return EmailResult(success=True, provider=self.name, message_id=msg["Message-ID"])
        except Exception as exc:
            logger.error("SMTP send failed", extra={"error": str(exc)})
            return EmailResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import aiosmtplib
            async with aiosmtplib.SMTP(
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                use_tls=settings.SMTP_TLS,
            ) as smtp:
                await smtp.noop()
            return True
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# AMAZON SES PROVIDER
# ──────────────────────────────────────────────────────────────

class AmazonSESProvider(BaseEmailProvider):
    name = "ses"

    def __init__(self) -> None:
        import boto3
        self._client = boto3.client(
            "ses",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )

    async def send(self, message: EmailMessage) -> EmailResult:
        import asyncio
        from_addr, from_name = self._default_from()
        source = f"{message.from_name or from_name} <{message.from_address or from_addr}>"

        kwargs: Dict[str, Any] = {
            "Source": source,
            "Destination": {"ToAddresses": [message.to]},
            "Message": {
                "Subject": {"Data": message.subject, "Charset": "UTF-8"},
                "Body": {
                    "Html": {"Data": message.html_body, "Charset": "UTF-8"},
                },
            },
        }
        if message.text_body:
            kwargs["Message"]["Body"]["Text"] = {"Data": message.text_body, "Charset": "UTF-8"}
        if settings.SES_CONFIGURATION_SET:
            kwargs["ConfigurationSetName"] = settings.SES_CONFIGURATION_SET

        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None, lambda: self._client.send_email(**kwargs)
            )
            return EmailResult(
                success=True,
                provider=self.name,
                message_id=response["MessageId"],
                provider_status="sent",
            )
        except Exception as exc:
            logger.error("SES send failed", extra={"error": str(exc)})
            return EmailResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            quota = await loop.run_in_executor(
                None, self._client.get_send_quota
            )
            return quota.get("MaxSendRate", 0) > 0
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# SENDGRID PROVIDER
# ──────────────────────────────────────────────────────────────

class SendGridProvider(BaseEmailProvider):
    name = "sendgrid"

    def __init__(self) -> None:
        if not settings.SENDGRID_API_KEY:
            raise EmailProviderError("SendGrid API key not configured.")
        from sendgrid import SendGridAPIClient
        self._client = SendGridAPIClient(api_key=settings.SENDGRID_API_KEY)

    async def send(self, message: EmailMessage) -> EmailResult:
        import asyncio
        from sendgrid.helpers.mail import Mail, Content

        from_addr, from_name = self._default_from()
        mail = Mail(
            from_email=(message.from_address or from_addr, message.from_name or from_name),
            to_emails=message.to,
            subject=message.subject,
            html_content=Content("text/html", message.html_body),
        )
        if message.text_body:
            mail.add_content(Content("text/plain", message.text_body))

        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None, lambda: self._client.send(mail)
            )
            success = 200 <= response.status_code < 300
            return EmailResult(
                success=success,
                provider=self.name,
                message_id=response.headers.get("X-Message-Id"),
                provider_status=str(response.status_code),
                error=None if success else response.body,
            )
        except Exception as exc:
            logger.error("SendGrid send failed", extra={"error": str(exc)})
            return EmailResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None, self._client.client.scopes.get
            )
            return response.status_code == 200
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# MAILGUN PROVIDER
# ──────────────────────────────────────────────────────────────

class MailgunProvider(BaseEmailProvider):
    name = "mailgun"

    def __init__(self) -> None:
        if not settings.MAILGUN_API_KEY or not settings.MAILGUN_DOMAIN:
            raise EmailProviderError("Mailgun credentials not configured.")
        self._api_key = settings.MAILGUN_API_KEY
        self._domain = settings.MAILGUN_DOMAIN
        self._base_url = f"https://api.mailgun.net/v3/{self._domain}"

    async def send(self, message: EmailMessage) -> EmailResult:
        import httpx
        from_addr, from_name = self._default_from()
        data = {
            "from": f"{message.from_name or from_name} <{message.from_address or from_addr}>",
            "to": message.to,
            "subject": message.subject,
            "html": message.html_body,
        }
        if message.text_body:
            data["text"] = message.text_body

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{self._base_url}/messages",
                    auth=("api", self._api_key),
                    data=data,
                )
                resp.raise_for_status()
                body = resp.json()
                return EmailResult(
                    success=True,
                    provider=self.name,
                    message_id=body.get("id"),
                    provider_status=body.get("message"),
                )
        except Exception as exc:
            logger.error("Mailgun send failed", extra={"error": str(exc)})
            return EmailResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(
                    f"https://api.mailgun.net/v3/domains/{self._domain}",
                    auth=("api", self._api_key),
                )
                return resp.status_code == 200
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# FACTORY & EMAIL SERVICE
# ──────────────────────────────────────────────────────────────

_EMAIL_PROVIDER_MAP: dict[str, type[BaseEmailProvider]] = {
    "smtp": SMTPProvider,
    "ses": AmazonSESProvider,
    "sendgrid": SendGridProvider,
    "mailgun": MailgunProvider,
}


class EmailProviderFactory:
    _instance: Optional[BaseEmailProvider] = None

    @classmethod
    def get_provider(cls, name: Optional[str] = None) -> BaseEmailProvider:
        provider_name = name or settings.EMAIL_PROVIDER
        if cls._instance is None:
            provider_class = _EMAIL_PROVIDER_MAP.get(provider_name)
            if not provider_class:
                raise EmailProviderError(f"Unknown email provider: {provider_name}")
            cls._instance = provider_class()
        return cls._instance


class EmailService:
    """
    Orchestrates email delivery with templating, retry, and DB logging.
    """

    def __init__(self, db=None) -> None:
        self.db = db
        self.provider = EmailProviderFactory.get_provider()

    async def send_otp_email(
        self,
        to: str,
        otp: str,
        purpose: str = "login",
        user_name: str = "Customer",
        otp_request_id=None,
        user_id=None,
    ) -> EmailResult:
        subject_map = {
            "login": "Your login OTP",
            "password_reset": "Password Reset OTP",
            "verify_email": "Email Verification OTP",
            "verify_phone": "Phone Verification OTP",
        }
        subject = subject_map.get(purpose, "Your OTP Code")
        html_body = self._render_otp_template(otp, purpose, user_name)
        text_body = f"Your OTP is: {otp}\nValid for {settings.OTP_EXPIRY_MINUTES} minutes.\nDo not share this code."

        message = EmailMessage(
            to=to,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            template_name="otp_email",
        )

        result = await self._send_with_retry(message)

        if self.db:
            await self._log_to_db(result, to, subject, "otp_email", otp_request_id, user_id)

        return result

    async def _send_with_retry(self, message: EmailMessage, max_retries: int = 2) -> EmailResult:
        import asyncio
        last_result = None
        for attempt in range(max_retries + 1):
            result = await self.provider.send(message)
            if result.success:
                return result
            last_result = result
            if attempt < max_retries:
                await asyncio.sleep(2 ** attempt)
        return last_result

    def _render_otp_template(self, otp: str, purpose: str, user_name: str) -> str:
        """Inline email template — production should use Jinja2 templates."""
        expiry = settings.OTP_EXPIRY_MINUTES
        purpose_label = purpose.replace("_", " ").title()
        return f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><title>Your OTP</title></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:#f5f5f5; margin:0; padding:40px 0;">
  <div style="max-width:480px; margin:0 auto; background:#ffffff; border-radius:12px; overflow:hidden; box-shadow:0 2px 12px rgba(0,0,0,0.08);">
    <div style="background:#1a3a5c; padding:32px 40px;">
      <h1 style="color:#ffffff; margin:0; font-size:22px; font-weight:600;">ISP OTP Platform</h1>
      <p style="color:#93b8d8; margin:4px 0 0; font-size:14px;">{purpose_label} Verification</p>
    </div>
    <div style="padding:40px;">
      <p style="color:#374151; font-size:16px; margin:0 0 24px;">Hi {user_name},</p>
      <p style="color:#374151; font-size:15px; margin:0 0 32px;">Your one-time password for <strong>{purpose_label}</strong> is:</p>
      <div style="background:#f0f4ff; border:2px dashed #4f76c8; border-radius:8px; padding:24px; text-align:center; margin:0 0 32px;">
        <span style="font-size:36px; font-weight:700; letter-spacing:8px; color:#1a3a5c; font-family:monospace;">{otp}</span>
      </div>
      <p style="color:#6b7280; font-size:14px; margin:0 0 8px;">⏱ This code expires in <strong>{expiry} minutes</strong>.</p>
      <p style="color:#6b7280; font-size:14px; margin:0;">🔒 Never share this code with anyone. ISP staff will never ask for your OTP.</p>
    </div>
    <div style="background:#f9fafb; padding:20px 40px; border-top:1px solid #e5e7eb;">
      <p style="color:#9ca3af; font-size:12px; margin:0;">If you did not request this, please ignore this email or contact support immediately.</p>
    </div>
  </div>
</body>
</html>"""

    async def _log_to_db(self, result: EmailResult, to: str, subject: str, template: str, otp_request_id, user_id) -> None:
        from app.models.models import EmailLog, EmailStatus
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        status = EmailStatus.SENT if result.success else EmailStatus.FAILED
        log = EmailLog(
            otp_request_id=otp_request_id,
            user_id=user_id,
            provider=result.provider,
            to_address=to,
            from_address=settings.EMAIL_FROM_ADDRESS,
            subject=subject,
            template_name=template,
            status=status,
            provider_message_id=result.message_id,
            provider_status=result.provider_status,
            provider_error=result.error,
            sent_at=now if result.success else None,
            failed_at=now if not result.success else None,
        )
        self.db.add(log)
