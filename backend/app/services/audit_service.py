"""Audit Service — appends immutable audit log entries."""
from __future__ import annotations
import uuid
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.models import AuditAction, AuditLog


class AuditService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def log(
        self,
        action: AuditAction,
        outcome: str,
        user_id: Optional[uuid.UUID] = None,
        actor_id: Optional[uuid.UUID] = None,
        resource: Optional[str] = None,
        resource_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        session_id: Optional[str] = None,
        changes: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        failure_reason: Optional[str] = None,
    ) -> AuditLog:
        entry = AuditLog(
            user_id=user_id,
            actor_id=actor_id or user_id,
            action=action,
            resource=resource,
            resource_id=resource_id,
            ip_address=ip_address,
            session_id=session_id,
            changes=changes,
            metadata=metadata,
            outcome=outcome,
            failure_reason=failure_reason,
        )
        self.db.add(entry)
        return entry
