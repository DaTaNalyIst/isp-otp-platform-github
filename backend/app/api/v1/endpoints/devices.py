"""Devices endpoint."""
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.middleware.auth_middleware import get_current_user
from app.models.models import Device, DeviceStatus, TrustedDevice, User
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone, timedelta
from app.core.config import settings
from app.core.security import generate_trust_token, compute_device_fingerprint

router = APIRouter()

class RegisterDeviceRequest(BaseModel):
    device_name: Optional[str] = None
    device_type: Optional[str] = None
    os: Optional[str] = None
    os_version: Optional[str] = None
    browser: Optional[str] = None
    fingerprint_components: Optional[dict] = None
    push_token: Optional[str] = None
    push_platform: Optional[str] = None

@router.get("/", summary="List user devices")
async def list_devices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Device).where(Device.user_id == current_user.id)
        .order_by(Device.last_seen_at.desc().nullsfirst())
    )
    devices = result.scalars().all()
    return {
        "devices": [
            {
                "id": str(d.id),
                "device_name": d.device_name,
                "device_type": d.device_type,
                "os": d.os,
                "browser": d.browser,
                "status": d.status.value,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            }
            for d in devices
        ]
    }

@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Register a device")
async def register_device(
    payload: RegisterDeviceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fingerprint = ""
    if payload.fingerprint_components:
        fingerprint = compute_device_fingerprint(payload.fingerprint_components)
    else:
        import secrets
        fingerprint = secrets.token_hex(32)

    existing = (await db.execute(
        select(Device).where(
            Device.user_id == current_user.id,
            Device.fingerprint == fingerprint,
        )
    )).scalar_one_or_none()

    if existing:
        existing.last_seen_at = datetime.now(timezone.utc)
        if payload.push_token:
            existing.push_token = payload.push_token
        return {"device_id": str(existing.id), "status": existing.status.value, "is_new": False}

    device = Device(
        user_id=current_user.id,
        device_name=payload.device_name,
        device_type=payload.device_type,
        os=payload.os,
        os_version=payload.os_version,
        browser=payload.browser,
        fingerprint=fingerprint,
        fingerprint_components=payload.fingerprint_components,
        status=DeviceStatus.UNTRUSTED,
        last_seen_at=datetime.now(timezone.utc),
        push_token=payload.push_token,
        push_platform=payload.push_platform,
    )
    db.add(device)
    await db.flush()
    return {"device_id": str(device.id), "status": device.status.value, "is_new": True}

@router.post("/{device_id}/trust", summary="Trust a device")
async def trust_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    device = await db.get(Device, device_id)
    if not device or device.user_id != current_user.id:
        from app.core.exceptions import AuthorizationError
        raise AuthorizationError("Device not found.")

    token_plain, token_hash = generate_trust_token()
    trusted = TrustedDevice(
        user_id=current_user.id,
        device_id=device.id,
        trust_token_hash=token_hash,
        trusted_until=datetime.now(timezone.utc) + timedelta(days=settings.TRUSTED_DEVICE_DAYS),
    )
    device.status = DeviceStatus.TRUSTED
    db.add(trusted)
    return {"trust_token": token_plain, "trusted_until": trusted.trusted_until.isoformat()}

@router.delete("/{device_id}", status_code=204, summary="Remove a device")
async def remove_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    device = await db.get(Device, device_id)
    if device and device.user_id == current_user.id:
        await db.delete(device)
