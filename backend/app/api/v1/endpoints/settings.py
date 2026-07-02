"""System settings endpoint."""
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.middleware.auth_middleware import require_role
from app.models.models import SystemSetting
from pydantic import BaseModel
from typing import Optional

router = APIRouter()
RequireAdmin = Depends(require_role("admin", "super_admin"))

class SettingUpdateRequest(BaseModel):
    value: str
    description: Optional[str] = None

@router.get("/", summary="Get all system settings")
async def get_settings(_=RequireAdmin, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(select(SystemSetting).order_by(SystemSetting.category, SystemSetting.key))
    settings = result.scalars().all()
    return {
        "settings": [
            {
                "id": str(s.id),
                "key": s.key,
                "value": "[SENSITIVE]" if s.is_sensitive else s.value,
                "value_type": s.value_type,
                "description": s.description,
                "category": s.category,
                "is_sensitive": s.is_sensitive,
                "updated_at": s.updated_at.isoformat(),
            }
            for s in settings
        ]
    }

@router.put("/{key}", summary="Update a system setting")
async def update_setting(
    key: str,
    payload: SettingUpdateRequest,
    _=RequireAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    setting = (await db.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )).scalar_one_or_none()

    if not setting:
        setting = SystemSetting(key=key, value=payload.value)
        db.add(setting)
    else:
        setting.value = payload.value
    if payload.description:
        setting.description = payload.description

    return {"key": key, "updated": True}
