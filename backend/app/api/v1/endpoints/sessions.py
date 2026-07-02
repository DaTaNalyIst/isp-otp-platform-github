"""Sessions endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.middleware.auth_middleware import get_current_user
from app.models.models import Session, User
from datetime import datetime, timezone

router = APIRouter()

@router.get("/", summary="List active sessions for current user")
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(Session).where(
            Session.user_id == current_user.id,
            Session.is_active == True,
            Session.expires_at > now,
        ).order_by(Session.created_at.desc())
    )
    sessions = result.scalars().all()
    return {
        "sessions": [
            {
                "id": str(s.id),
                "ip_address": str(s.ip_address) if s.ip_address else None,
                "user_agent": s.user_agent,
                "created_at": s.created_at.isoformat(),
                "last_activity_at": s.last_activity_at.isoformat(),
                "expires_at": s.expires_at.isoformat(),
            }
            for s in sessions
        ]
    }

@router.delete("/{session_id}", status_code=204, summary="Revoke a specific session")
async def revoke_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    session = await db.get(Session, session_id)
    if session and session.user_id == current_user.id:
        session.is_active = False
        session.revoked_at = datetime.now(timezone.utc)
        from app.core.redis import get_session_redis
        from app.core.config import settings
        redis = get_session_redis()
        await redis.setex(f"blacklist:{session.jti}", settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, "revoked")
