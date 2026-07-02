"""
Seed Script — Default roles, permissions, and admin user.
Run after first migration: python scripts/seed_roles.py
"""
import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.config import settings
from app.core.security import hash_password, generate_customer_id
from app.models.models import Permission, Role, RolePermission, User, UserStatus


ROLES = [
    {"name": "Super Admin", "slug": "super_admin", "is_system": True, "description": "Full platform access"},
    {"name": "Admin",       "slug": "admin",       "is_system": True, "description": "Administrative access"},
    {"name": "Staff",       "slug": "staff",       "is_system": True, "description": "ISP staff access"},
    {"name": "Technician",  "slug": "technician",  "is_system": True, "description": "Field technician access"},
    {"name": "Customer",    "slug": "customer",    "is_system": True, "description": "Customer self-service"},
]

PERMISSIONS = [
    # Users
    ("users", "read"),  ("users", "create"), ("users", "update"), ("users", "delete"),
    # OTP
    ("otp", "generate"), ("otp", "verify"), ("otp", "resend"),
    # Admin
    ("admin", "dashboard"), ("admin", "reports"), ("admin", "settings"),
    # Sessions
    ("sessions", "read"), ("sessions", "revoke"),
    # Devices
    ("devices", "read"), ("devices", "trust"), ("devices", "remove"),
    # Audit
    ("audit", "read"),
    # Roles
    ("roles", "read"), ("roles", "manage"),
]

ROLE_PERMISSIONS = {
    "super_admin": "*",   # all
    "admin": [
        "users:read", "users:update", "users:create",
        "otp:generate", "otp:verify", "otp:resend",
        "admin:dashboard", "admin:reports", "admin:settings",
        "sessions:read", "sessions:revoke",
        "devices:read", "devices:trust", "devices:remove",
        "audit:read", "roles:read",
    ],
    "staff": [
        "users:read", "otp:generate", "otp:verify",
        "sessions:read", "devices:read",
    ],
    "technician": [
        "otp:generate", "otp:verify", "devices:read",
    ],
    "customer": [
        "otp:generate", "otp:verify", "otp:resend",
        "sessions:read", "sessions:revoke",
        "devices:read", "devices:trust", "devices:remove",
    ],
}


async def seed(db: AsyncSession) -> None:
    print("🌱 Seeding roles and permissions...")

    # Create permissions
    perm_map: dict[str, Permission] = {}
    for resource, action in PERMISSIONS:
        key = f"{resource}:{action}"
        existing = (await db.execute(
            select(Permission).where(Permission.resource == resource, Permission.action == action)
        )).scalar_one_or_none()

        if not existing:
            perm = Permission(resource=resource, action=action, description=f"Can {action} {resource}")
            db.add(perm)
            await db.flush()
            perm_map[key] = perm
            print(f"  ✓ Permission: {key}")
        else:
            perm_map[key] = existing

    # Create roles
    role_map: dict[str, Role] = {}
    for role_data in ROLES:
        existing = (await db.execute(
            select(Role).where(Role.slug == role_data["slug"])
        )).scalar_one_or_none()

        if not existing:
            role = Role(**role_data)
            db.add(role)
            await db.flush()
            role_map[role_data["slug"]] = role
            print(f"  ✓ Role: {role_data['slug']}")
        else:
            role_map[role_data["slug"]] = existing

    # Assign permissions to roles
    for role_slug, perms in ROLE_PERMISSIONS.items():
        role = role_map.get(role_slug)
        if not role:
            continue

        if perms == "*":
            assigned_perms = list(perm_map.values())
        else:
            assigned_perms = [perm_map[p] for p in perms if p in perm_map]

        for perm in assigned_perms:
            existing_rp = (await db.execute(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == perm.id,
                )
            )).scalar_one_or_none()

            if not existing_rp:
                rp = RolePermission(role_id=role.id, permission_id=perm.id)
                db.add(rp)

    # Create default super admin
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@ispotp.com")
    admin_password = os.environ.get("ADMIN_PASSWORD", "ChangeMe@12345!")

    existing_admin = (await db.execute(
        select(User).where(User.email == admin_email)
    )).scalar_one_or_none()

    if not existing_admin:
        super_admin_role = role_map.get("super_admin")
        admin_user = User(
            email=admin_email,
            first_name="Super",
            last_name="Admin",
            password_hash=hash_password(admin_password),
            status=UserStatus.ACTIVE,
            email_verified=True,
            role_id=super_admin_role.id if super_admin_role else None,
            customer_id=generate_customer_id(),
        )
        db.add(admin_user)
        print(f"\n  👤 Default admin created: {admin_email}")
        print(f"  ⚠️  Change password immediately: {admin_password}")

    await db.commit()
    print("\n✅ Seeding complete!")


async def main() -> None:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
