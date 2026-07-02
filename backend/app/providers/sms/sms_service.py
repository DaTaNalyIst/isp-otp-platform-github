"""
SMS Provider Abstraction Layer.

Architecture:
  BaseSMSProvider (ABC)
    ├── TwilioProvider
    ├── AfricasTalkingProvider
    ├── InfobipProvider
    └── VonageProvider

  SMSProviderFactory — instantiates the configured provider
  SMSService — wraps provider with logging, fallback, retry
"""
from __future__ import annotations

import abc
import logging
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings
from app.core.exceptions import SMSProviderError

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# DATA TRANSFER OBJECTS
# ──────────────────────────────────────────────────────────────

@dataclass
class SMSMessage:
    to: str
    body: str
    from_number: Optional[str] = None


@dataclass
class SMSResult:
    success: bool
    provider: str
    message_id: Optional[str] = None
    provider_status: Optional[str] = None
    error: Optional[str] = None
    cost_units: Optional[float] = None
    cost_currency: Optional[str] = None
    segment_count: int = 1


# ──────────────────────────────────────────────────────────────
# BASE PROVIDER
# ──────────────────────────────────────────────────────────────

class BaseSMSProvider(abc.ABC):
    """Abstract base class all SMS providers must implement."""

    name: str = "base"

    @abc.abstractmethod
    async def send(self, message: SMSMessage) -> SMSResult:
        """Send an SMS message. Must be idempotent-safe."""
        ...

    @abc.abstractmethod
    async def health_check(self) -> bool:
        """Return True if provider is reachable and healthy."""
        ...

    def _mask_number(self, number: str) -> str:
        """Mask phone number for logging: +254712***456"""
        if len(number) <= 6:
            return "***"
        return f"{number[:4]}***{number[-3:]}"


# ──────────────────────────────────────────────────────────────
# TWILIO PROVIDER
# ──────────────────────────────────────────────────────────────

class TwilioProvider(BaseSMSProvider):
    name = "twilio"

    def __init__(self) -> None:
        if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN:
            raise SMSProviderError("Twilio credentials not configured.")
        # Import lazily to avoid hard dependency when not using Twilio
        from twilio.rest import Client
        self._client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        self._from = settings.TWILIO_FROM_NUMBER
        self._messaging_service = settings.TWILIO_MESSAGING_SERVICE_SID

    async def send(self, message: SMSMessage) -> SMSResult:
        import asyncio
        try:
            kwargs = {
                "to": message.to,
                "body": message.body,
            }
            if self._messaging_service:
                kwargs["messaging_service_sid"] = self._messaging_service
            else:
                kwargs["from_"] = message.from_number or self._from

            # Twilio SDK is sync; run in thread pool
            loop = asyncio.get_event_loop()
            msg = await loop.run_in_executor(
                None,
                lambda: self._client.messages.create(**kwargs),
            )
            logger.info(
                "SMS sent via Twilio",
                extra={"to": self._mask_number(message.to), "sid": msg.sid},
            )
            return SMSResult(
                success=True,
                provider=self.name,
                message_id=msg.sid,
                provider_status=msg.status,
                cost_units=float(msg.price) if msg.price else None,
                cost_currency=msg.price_unit,
                segment_count=msg.num_segments,
            )
        except Exception as exc:
            logger.error("Twilio send failed", extra={"error": str(exc)})
            return SMSResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            account = await loop.run_in_executor(
                None, lambda: self._client.api.accounts(settings.TWILIO_ACCOUNT_SID).fetch()
            )
            return account.status == "active"
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# AFRICA'S TALKING PROVIDER
# ──────────────────────────────────────────────────────────────

class AfricasTalkingProvider(BaseSMSProvider):
    name = "africas_talking"

    def __init__(self) -> None:
        if not settings.AT_API_KEY or not settings.AT_USERNAME:
            raise SMSProviderError("Africa's Talking credentials not configured.")
        import africastalking
        africastalking.initialize(
            username=settings.AT_USERNAME,
            api_key=settings.AT_API_KEY,
        )
        self._sms = africastalking.SMS
        self._from = settings.AT_FROM_NUMBER

    async def send(self, message: SMSMessage) -> SMSResult:
        import asyncio
        try:
            kwargs = {
                "recipients": [message.to],
                "message": message.body,
            }
            if self._from:
                kwargs["sender_id"] = self._from

            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None, lambda: self._sms.send(**kwargs)
            )

            recipients = response.get("SMSMessageData", {}).get("Recipients", [])
            if recipients:
                r = recipients[0]
                success = r.get("status") in ("Success", "Sent")
                return SMSResult(
                    success=success,
                    provider=self.name,
                    message_id=r.get("messageId"),
                    provider_status=r.get("status"),
                    cost_units=float(r.get("cost", "0").replace("KES ", "").replace("USD ", "")),
                    cost_currency="KES",
                )
            return SMSResult(success=False, provider=self.name, error="No recipient in response")

        except Exception as exc:
            logger.error("Africa's Talking send failed", extra={"error": str(exc)})
            return SMSResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: self._sms.fetch_messages(last_received_id=0))
            return True
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# INFOBIP PROVIDER
# ──────────────────────────────────────────────────────────────

class InfobipProvider(BaseSMSProvider):
    name = "infobip"

    def __init__(self) -> None:
        if not settings.INFOBIP_API_KEY or not settings.INFOBIP_BASE_URL:
            raise SMSProviderError("Infobip credentials not configured.")
        import httpx
        self._base_url = settings.INFOBIP_BASE_URL.rstrip("/")
        self._headers = {
            "Authorization": f"App {settings.INFOBIP_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self._from = settings.INFOBIP_FROM_NUMBER or "InfoSMS"

    async def send(self, message: SMSMessage) -> SMSResult:
        import httpx
        payload = {
            "messages": [{
                "destinations": [{"to": message.to}],
                "from": message.from_number or self._from,
                "text": message.body,
            }]
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{self._base_url}/sms/2/text/advanced",
                    json=payload,
                    headers=self._headers,
                )
                resp.raise_for_status()
                data = resp.json()
                msg_data = data.get("messages", [{}])[0]
                status = msg_data.get("status", {})
                success = status.get("groupName") in ("PENDING", "DELIVERED")
                return SMSResult(
                    success=success,
                    provider=self.name,
                    message_id=msg_data.get("messageId"),
                    provider_status=status.get("name"),
                )
        except Exception as exc:
            logger.error("Infobip send failed", extra={"error": str(exc)})
            return SMSResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(
                    f"{self._base_url}/sms/1/bulkQueryStatus",
                    headers=self._headers,
                    params={"bulkId": "health_check"},
                )
                return resp.status_code < 500
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# VONAGE PROVIDER
# ──────────────────────────────────────────────────────────────

class VonageProvider(BaseSMSProvider):
    name = "vonage"

    def __init__(self) -> None:
        if not settings.VONAGE_API_KEY or not settings.VONAGE_API_SECRET:
            raise SMSProviderError("Vonage credentials not configured.")
        import vonage
        self._client = vonage.Client(
            key=settings.VONAGE_API_KEY,
            secret=settings.VONAGE_API_SECRET,
        )
        self._sms = vonage.Sms(self._client)
        self._from = settings.VONAGE_FROM_NUMBER or "ISP-OTP"

    async def send(self, message: SMSMessage) -> SMSResult:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self._sms.send_message({
                    "from": message.from_number or self._from,
                    "to": message.to,
                    "text": message.body,
                }),
            )
            msgs = response.get("messages", [{}])
            if msgs:
                m = msgs[0]
                success = m.get("status") == "0"
                return SMSResult(
                    success=success,
                    provider=self.name,
                    message_id=m.get("message-id"),
                    provider_status="sent" if success else m.get("error-text"),
                    error=None if success else m.get("error-text"),
                )
            return SMSResult(success=False, provider=self.name, error="Empty response")
        except Exception as exc:
            logger.error("Vonage send failed", extra={"error": str(exc)})
            return SMSResult(success=False, provider=self.name, error=str(exc))

    async def health_check(self) -> bool:
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None, lambda: self._client.get_balance()
            )
            return float(result.get("value", 0)) > 0
        except Exception:
            return False


# ──────────────────────────────────────────────────────────────
# FACTORY
# ──────────────────────────────────────────────────────────────

_PROVIDER_MAP: dict[str, type[BaseSMSProvider]] = {
    "twilio": TwilioProvider,
    "africas_talking": AfricasTalkingProvider,
    "infobip": InfobipProvider,
    "vonage": VonageProvider,
}


class SMSProviderFactory:
    _instance: Optional[BaseSMSProvider] = None

    @classmethod
    def get_provider(cls, name: Optional[str] = None) -> BaseSMSProvider:
        provider_name = name or settings.SMS_PROVIDER
        if cls._instance is None or (name and type(cls._instance).name != name):
            provider_class = _PROVIDER_MAP.get(provider_name)
            if not provider_class:
                raise SMSProviderError(f"Unknown SMS provider: {provider_name}")
            cls._instance = provider_class()
        return cls._instance


# ──────────────────────────────────────────────────────────────
# SMS SERVICE (wraps provider with logging & retry)
# ──────────────────────────────────────────────────────────────

class SMSService:
    """
    Orchestrates SMS delivery with:
    - Automatic retry (up to 2 times)
    - Provider fallback (primary → secondary)
    - DB log persistence
    - OTP message templating
    """

    OTP_TEMPLATE = "Your {purpose} OTP for {service} is: {otp}. Valid for {expiry} minutes. Do not share."

    def __init__(self, db=None) -> None:
        self.db = db
        self.provider = SMSProviderFactory.get_provider()

    def build_otp_message(
        self,
        otp: str,
        purpose: str = "login",
        service: str = "ISP Portal",
        expiry: int = None,
    ) -> str:
        return self.OTP_TEMPLATE.format(
            otp=otp,
            purpose=purpose,
            service=service,
            expiry=expiry or settings.OTP_EXPIRY_MINUTES,
        )

    async def send_otp(
        self,
        to: str,
        otp: str,
        purpose: str = "login",
        otp_request_id=None,
        user_id=None,
    ) -> SMSResult:
        """Send OTP via SMS with logging."""
        body = self.build_otp_message(otp, purpose)
        message = SMSMessage(to=to, body=body)

        result = await self._send_with_retry(message)

        # Persist SMS log
        if self.db:
            await self._log_to_db(
                result=result,
                to=to,
                message_length=len(body),
                otp_request_id=otp_request_id,
                user_id=user_id,
            )

        return result

    async def _send_with_retry(
        self,
        message: SMSMessage,
        max_retries: int = 2,
    ) -> SMSResult:
        """Retry on transient failures with exponential backoff."""
        import asyncio
        last_result = None
        for attempt in range(max_retries + 1):
            result = await self.provider.send(message)
            if result.success:
                return result
            last_result = result
            if attempt < max_retries:
                await asyncio.sleep(2 ** attempt)  # 1s, 2s backoff
        return last_result

    async def _log_to_db(self, result: SMSResult, to: str, message_length: int, otp_request_id, user_id) -> None:
        """Persist SMS delivery log."""
        from app.models.models import SMSLog, SMSStatus
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        status = SMSStatus.SENT if result.success else SMSStatus.FAILED
        log = SMSLog(
            otp_request_id=otp_request_id,
            user_id=user_id,
            provider=result.provider,
            to_number=to,
            message_length=message_length,
            status=status,
            provider_message_id=result.message_id,
            provider_status=result.provider_status,
            provider_error=result.error,
            sent_at=now if result.success else None,
            failed_at=now if not result.success else None,
            cost_units=result.cost_units,
            cost_currency=result.cost_currency,
        )
        self.db.add(log)
