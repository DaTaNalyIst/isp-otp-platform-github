"""Initial schema — all tables

Revision ID: 001_initial_schema
Revises:
Create Date: 2025-01-01 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── ENUMs ─────────────────────────────────────────────────
    op.execute("CREATE TYPE userrole AS ENUM ('customer','technician','staff','admin','super_admin')")
    op.execute("CREATE TYPE userstatus AS ENUM ('active','inactive','suspended','pending_verification','locked')")
    op.execute("CREATE TYPE otptype AS ENUM ('numeric_4','numeric_6','numeric_8','alphanumeric_6','alphanumeric_8')")
    op.execute("CREATE TYPE otpchannel AS ENUM ('sms','email','authenticator')")
    op.execute("CREATE TYPE otpstatus AS ENUM ('pending','verified','expired','revoked','failed')")
    op.execute("CREATE TYPE devicestatus AS ENUM ('trusted','untrusted','blocked')")
    op.execute("CREATE TYPE smsstatus AS ENUM ('queued','sent','delivered','failed','undelivered')")
    op.execute("CREATE TYPE emailstatus AS ENUM ('queued','sent','delivered','bounced','failed','spam')")
    op.execute("CREATE TYPE auditaction AS ENUM ('create','read','update','delete','login','logout','otp_generate','otp_verify','otp_fail','lockout','unlock','permission_change','settings_change','api_key_create','api_key_revoke')")

    # ── Roles ─────────────────────────────────────────────────
    op.create_table(
        'roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(64), nullable=False, unique=True),
        sa.Column('slug', sa.String(64), nullable=False, unique=True),
        sa.Column('description', sa.Text),
        sa.Column('is_system', sa.Boolean, default=False),
        sa.Column('is_deleted', sa.Boolean, default=False, nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── Permissions ───────────────────────────────────────────
    op.create_table(
        'permissions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('resource', sa.String(64), nullable=False),
        sa.Column('action', sa.String(64), nullable=False),
        sa.Column('description', sa.Text),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('resource', 'action', name='uq_permission_resource_action'),
    )

    # ── Users ─────────────────────────────────────────────────
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('email', sa.String(255), nullable=False, unique=True),
        sa.Column('phone', sa.String(20)),
        sa.Column('username', sa.String(64), unique=True),
        sa.Column('first_name', sa.String(128), nullable=False),
        sa.Column('last_name', sa.String(128), nullable=False),
        sa.Column('display_name', sa.String(256)),
        sa.Column('password_hash', sa.String(256)),
        sa.Column('role_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('roles.id', ondelete='SET NULL')),
        sa.Column('status', sa.String(32), nullable=False, default='pending_verification'),
        sa.Column('email_verified', sa.Boolean, default=False),
        sa.Column('phone_verified', sa.Boolean, default=False),
        sa.Column('email_verified_at', sa.DateTime(timezone=True)),
        sa.Column('phone_verified_at', sa.DateTime(timezone=True)),
        sa.Column('totp_secret', sa.String(64)),
        sa.Column('totp_enabled', sa.Boolean, default=False),
        sa.Column('password_changed_at', sa.DateTime(timezone=True)),
        sa.Column('force_password_change', sa.Boolean, default=False),
        sa.Column('last_login_at', sa.DateTime(timezone=True)),
        sa.Column('last_login_ip', sa.String(45)),
        sa.Column('customer_id', sa.String(64), unique=True),
        sa.Column('service_plan', sa.String(64)),
        sa.Column('service_area', sa.String(128)),
        sa.Column('metadata', postgresql.JSONB, default=dict),
        sa.Column('avatar_url', sa.Text),
        sa.Column('timezone', sa.String(64), default='UTC'),
        sa.Column('language', sa.String(10), default='en'),
        sa.Column('notification_prefs', postgresql.JSONB, default=dict),
        sa.Column('is_deleted', sa.Boolean, default=False, nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('ix_users_phone', 'users', ['phone'])
    op.create_index('ix_users_customer_id', 'users', ['customer_id'])
    op.create_index('ix_users_role_id', 'users', ['role_id'])
    op.create_index('ix_users_status', 'users', ['status'])
    op.create_index('ix_users_is_deleted', 'users', ['is_deleted'])

    # ── Role Permissions ──────────────────────────────────────
    op.create_table(
        'role_permissions',
        sa.Column('role_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('permission_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('permissions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('granted_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('granted_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
    )

    # ── Devices ───────────────────────────────────────────────
    op.create_table(
        'devices',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('device_name', sa.String(256)),
        sa.Column('device_type', sa.String(64)),
        sa.Column('os', sa.String(64)),
        sa.Column('os_version', sa.String(32)),
        sa.Column('browser', sa.String(64)),
        sa.Column('browser_version', sa.String(32)),
        sa.Column('app_version', sa.String(32)),
        sa.Column('fingerprint', sa.String(256), nullable=False),
        sa.Column('fingerprint_components', postgresql.JSONB),
        sa.Column('status', sa.String(16), default='untrusted'),
        sa.Column('last_seen_at', sa.DateTime(timezone=True)),
        sa.Column('last_seen_ip', postgresql.INET),
        sa.Column('push_token', sa.Text),
        sa.Column('push_platform', sa.String(16)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('user_id', 'fingerprint', name='uq_device_user_fingerprint'),
    )
    op.create_index('ix_devices_user_id', 'devices', ['user_id'])
    op.create_index('ix_devices_fingerprint', 'devices', ['fingerprint'])

    # ── Trusted Devices ───────────────────────────────────────
    op.create_table(
        'trusted_devices',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('device_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('devices.id', ondelete='CASCADE'), nullable=False),
        sa.Column('trust_token_hash', sa.String(256), unique=True, nullable=False),
        sa.Column('trusted_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('trusted_until', sa.DateTime(timezone=True)),
        sa.Column('trusted_by_ip', postgresql.INET),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('user_id', 'device_id', name='uq_trusted_user_device'),
    )

    # ── OTP Requests ──────────────────────────────────────────
    op.create_table(
        'otp_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('device_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('devices.id', ondelete='SET NULL')),
        sa.Column('otp_type', sa.String(20), nullable=False),
        sa.Column('channel', sa.String(20), nullable=False),
        sa.Column('status', sa.String(20), default='pending', nullable=False),
        sa.Column('destination', sa.String(255), nullable=False),
        sa.Column('purpose', sa.String(64), nullable=False),
        sa.Column('context_hash', sa.String(256)),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('device_fingerprint', sa.String(256)),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('verified_at', sa.DateTime(timezone=True)),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('attempt_count', sa.Integer, default=0),
        sa.Column('max_attempts', sa.Integer, default=5),
        sa.Column('resend_count', sa.Integer, default=0),
        sa.Column('max_resends', sa.Integer, default=3),
        sa.Column('last_resent_at', sa.DateTime(timezone=True)),
        sa.Column('provider_name', sa.String(64)),
        sa.Column('provider_message_id', sa.String(256)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_otp_requests_user_id', 'otp_requests', ['user_id'])
    op.create_index('ix_otp_requests_status', 'otp_requests', ['status'])
    op.create_index('ix_otp_requests_expires_at', 'otp_requests', ['expires_at'])
    op.create_index('ix_otp_requests_user_purpose', 'otp_requests', ['user_id', 'purpose'])

    # ── OTP Codes ─────────────────────────────────────────────
    op.create_table(
        'otp_codes',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('otp_request_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('otp_requests.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('code_hash', sa.String(256), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_otp_codes_request_id', 'otp_codes', ['otp_request_id'])

    # ── Sessions ──────────────────────────────────────────────
    op.create_table(
        'sessions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('device_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('devices.id', ondelete='SET NULL')),
        sa.Column('jti', sa.String(256), unique=True, nullable=False),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('device_fingerprint', sa.String(256)),
        sa.Column('country_code', sa.String(2)),
        sa.Column('city', sa.String(128)),
        sa.Column('latitude', sa.Numeric(10, 7)),
        sa.Column('longitude', sa.Numeric(10, 7)),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_activity_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_sessions_user_id', 'sessions', ['user_id'])
    op.create_index('ix_sessions_jti', 'sessions', ['jti'])
    op.create_index('ix_sessions_is_active', 'sessions', ['is_active'])
    op.create_index('ix_sessions_expires_at', 'sessions', ['expires_at'])

    # ── Refresh Tokens ────────────────────────────────────────
    op.create_table(
        'refresh_tokens',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('sessions.id', ondelete='CASCADE')),
        sa.Column('token_hash', sa.String(256), unique=True, nullable=False),
        sa.Column('family', sa.String(256), nullable=False),
        sa.Column('generation', sa.Integer, default=1),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True)),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('is_revoked', sa.Boolean, default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_refresh_tokens_user_id', 'refresh_tokens', ['user_id'])
    op.create_index('ix_refresh_tokens_token_hash', 'refresh_tokens', ['token_hash'])
    op.create_index('ix_refresh_tokens_family', 'refresh_tokens', ['family'])
    op.create_index('ix_refresh_tokens_is_revoked', 'refresh_tokens', ['is_revoked'])

    # ── API Keys ──────────────────────────────────────────────
    op.create_table(
        'api_keys',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(128), nullable=False),
        sa.Column('key_prefix', sa.String(16), nullable=False),
        sa.Column('key_hash', sa.String(256), unique=True, nullable=False),
        sa.Column('scopes', postgresql.JSONB, default=list),
        sa.Column('allowed_ips', postgresql.JSONB, default=list),
        sa.Column('rate_limit_per_minute', sa.Integer, default=60),
        sa.Column('expires_at', sa.DateTime(timezone=True)),
        sa.Column('last_used_at', sa.DateTime(timezone=True)),
        sa.Column('last_used_ip', postgresql.INET),
        sa.Column('use_count', sa.Integer, default=0),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('is_deleted', sa.Boolean, default=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_api_keys_user_id', 'api_keys', ['user_id'])
    op.create_index('ix_api_keys_key_hash', 'api_keys', ['key_hash'])

    # ── Audit Logs ────────────────────────────────────────────
    op.create_table(
        'audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('actor_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('action', sa.String(32), nullable=False),
        sa.Column('resource', sa.String(64)),
        sa.Column('resource_id', sa.String(256)),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('session_id', sa.String(256)),
        sa.Column('changes', postgresql.JSONB),
        sa.Column('metadata', postgresql.JSONB),
        sa.Column('outcome', sa.String(16), nullable=False),
        sa.Column('failure_reason', sa.Text),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_audit_logs_user_id', 'audit_logs', ['user_id'])
    op.create_index('ix_audit_logs_action', 'audit_logs', ['action'])
    op.create_index('ix_audit_logs_created_at', 'audit_logs', ['created_at'])

    # ── SMS Logs ──────────────────────────────────────────────
    op.create_table(
        'sms_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('otp_request_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('otp_requests.id', ondelete='SET NULL')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('provider', sa.String(64), nullable=False),
        sa.Column('to_number', sa.String(20), nullable=False),
        sa.Column('from_number', sa.String(20)),
        sa.Column('message_preview', sa.String(50)),
        sa.Column('message_length', sa.Integer),
        sa.Column('segment_count', sa.Integer, default=1),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('provider_message_id', sa.String(256)),
        sa.Column('provider_status', sa.String(64)),
        sa.Column('provider_error', sa.Text),
        sa.Column('sent_at', sa.DateTime(timezone=True)),
        sa.Column('delivered_at', sa.DateTime(timezone=True)),
        sa.Column('failed_at', sa.DateTime(timezone=True)),
        sa.Column('cost_units', sa.Numeric(10, 6)),
        sa.Column('cost_currency', sa.String(8)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_sms_logs_status', 'sms_logs', ['status'])
    op.create_index('ix_sms_logs_created_at', 'sms_logs', ['created_at'])

    # ── Email Logs ────────────────────────────────────────────
    op.create_table(
        'email_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('otp_request_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('otp_requests.id', ondelete='SET NULL')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('provider', sa.String(64), nullable=False),
        sa.Column('to_address', sa.String(255), nullable=False),
        sa.Column('from_address', sa.String(255), nullable=False),
        sa.Column('subject', sa.String(512), nullable=False),
        sa.Column('template_name', sa.String(128)),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('provider_message_id', sa.String(256)),
        sa.Column('provider_status', sa.String(64)),
        sa.Column('provider_error', sa.Text),
        sa.Column('sent_at', sa.DateTime(timezone=True)),
        sa.Column('delivered_at', sa.DateTime(timezone=True)),
        sa.Column('opened_at', sa.DateTime(timezone=True)),
        sa.Column('bounced_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_email_logs_status', 'email_logs', ['status'])

    # ── Login History ─────────────────────────────────────────
    op.create_table(
        'login_history',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('login_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('device_fingerprint', sa.String(256)),
        sa.Column('country_code', sa.String(2)),
        sa.Column('city', sa.String(128)),
        sa.Column('method', sa.String(32)),
        sa.Column('success', sa.Boolean, nullable=False),
        sa.Column('failure_reason', sa.String(256)),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('sessions.id', ondelete='SET NULL')),
    )
    op.create_index('ix_login_history_user_id', 'login_history', ['user_id'])
    op.create_index('ix_login_history_login_at', 'login_history', ['login_at'])
    op.create_index('ix_login_history_success', 'login_history', ['success'])

    # ── Failed Attempts ───────────────────────────────────────
    op.create_table(
        'failed_attempts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE')),
        sa.Column('attempt_type', sa.String(32), nullable=False),
        sa.Column('identifier', sa.String(256), nullable=False),
        sa.Column('ip_address', postgresql.INET),
        sa.Column('user_agent', sa.Text),
        sa.Column('device_fingerprint', sa.String(256)),
        sa.Column('attempted_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('reason', sa.String(256)),
    )
    op.create_index('ix_failed_attempts_user_id', 'failed_attempts', ['user_id'])
    op.create_index('ix_failed_attempts_attempted_at', 'failed_attempts', ['attempted_at'])
    op.create_index('ix_failed_attempts_ip', 'failed_attempts', ['ip_address'])

    # ── Lockouts ──────────────────────────────────────────────
    op.create_table(
        'lockouts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('reason', sa.String(256), nullable=False),
        sa.Column('lockout_type', sa.String(32), nullable=False),
        sa.Column('locked_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('expires_at', sa.DateTime(timezone=True)),
        sa.Column('unlocked_at', sa.DateTime(timezone=True)),
        sa.Column('unlocked_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('trigger_ip', postgresql.INET),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_lockouts_user_id', 'lockouts', ['user_id'])
    op.create_index('ix_lockouts_is_active', 'lockouts', ['is_active'])

    # ── System Settings ───────────────────────────────────────
    op.create_table(
        'system_settings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('key', sa.String(128), unique=True, nullable=False),
        sa.Column('value', sa.Text),
        sa.Column('value_type', sa.String(16), default='string'),
        sa.Column('description', sa.Text),
        sa.Column('is_sensitive', sa.Boolean, default=False),
        sa.Column('category', sa.String(64)),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── Notifications ─────────────────────────────────────────
    op.create_table(
        'notifications',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(256), nullable=False),
        sa.Column('body', sa.Text, nullable=False),
        sa.Column('category', sa.String(64), nullable=False),
        sa.Column('data', postgresql.JSONB),
        sa.Column('read_at', sa.DateTime(timezone=True)),
        sa.Column('sent_via_push', sa.Boolean, default=False),
        sa.Column('push_sent_at', sa.DateTime(timezone=True)),
        sa.Column('is_read', sa.Boolean, default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_notifications_user_id', 'notifications', ['user_id'])
    op.create_index('ix_notifications_is_read', 'notifications', ['is_read'])

    # ── Support Tickets ───────────────────────────────────────
    op.create_table(
        'support_tickets',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('assigned_to', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('ticket_number', sa.String(32), unique=True, nullable=False),
        sa.Column('subject', sa.String(512), nullable=False),
        sa.Column('description', sa.Text, nullable=False),
        sa.Column('category', sa.String(64), nullable=False),
        sa.Column('status', sa.String(32), default='open'),
        sa.Column('priority', sa.String(16), default='medium'),
        sa.Column('resolved_at', sa.DateTime(timezone=True)),
        sa.Column('closed_at', sa.DateTime(timezone=True)),
        sa.Column('metadata', postgresql.JSONB),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ── System Events ─────────────────────────────────────────
    op.create_table(
        'system_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('event_type', sa.String(64), nullable=False),
        sa.Column('severity', sa.String(16), nullable=False),
        sa.Column('source', sa.String(128), nullable=False),
        sa.Column('message', sa.Text, nullable=False),
        sa.Column('data', postgresql.JSONB),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('acknowledged_at', sa.DateTime(timezone=True)),
        sa.Column('acknowledged_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL')),
    )
    op.create_index('ix_system_events_event_type', 'system_events', ['event_type'])
    op.create_index('ix_system_events_severity', 'system_events', ['severity'])
    op.create_index('ix_system_events_created_at', 'system_events', ['created_at'])

    # ── Default system settings ───────────────────────────────
    op.execute("""
        INSERT INTO system_settings (id, key, value, value_type, description, category)
        VALUES
            (gen_random_uuid(), 'otp.expiry_minutes', '10', 'int', 'OTP expiry in minutes', 'otp'),
            (gen_random_uuid(), 'otp.max_attempts', '5', 'int', 'Maximum OTP verification attempts', 'otp'),
            (gen_random_uuid(), 'otp.max_resends', '3', 'int', 'Maximum OTP resend count', 'otp'),
            (gen_random_uuid(), 'security.lockout_threshold', '5', 'int', 'Failed attempts before lockout', 'security'),
            (gen_random_uuid(), 'security.lockout_minutes', '30', 'int', 'Lockout duration in minutes', 'security'),
            (gen_random_uuid(), 'security.trusted_device_days', '30', 'int', 'Days a device stays trusted', 'security')
    """)


def downgrade() -> None:
    op.drop_table('system_events')
    op.drop_table('support_tickets')
    op.drop_table('notifications')
    op.drop_table('system_settings')
    op.drop_table('lockouts')
    op.drop_table('failed_attempts')
    op.drop_table('login_history')
    op.drop_table('email_logs')
    op.drop_table('sms_logs')
    op.drop_table('audit_logs')
    op.drop_table('api_keys')
    op.drop_table('refresh_tokens')
    op.drop_table('sessions')
    op.drop_table('otp_codes')
    op.drop_table('otp_requests')
    op.drop_table('trusted_devices')
    op.drop_table('devices')
    op.drop_table('role_permissions')
    op.drop_table('users')
    op.drop_table('permissions')
    op.drop_table('roles')
    op.execute("DROP TYPE IF EXISTS auditaction")
    op.execute("DROP TYPE IF EXISTS emailstatus")
    op.execute("DROP TYPE IF EXISTS smsstatus")
    op.execute("DROP TYPE IF EXISTS devicestatus")
    op.execute("DROP TYPE IF EXISTS otpstatus")
    op.execute("DROP TYPE IF EXISTS otpchannel")
    op.execute("DROP TYPE IF EXISTS otptype")
    op.execute("DROP TYPE IF EXISTS userstatus")
    op.execute("DROP TYPE IF EXISTS userrole")
