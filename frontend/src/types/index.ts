// ──────────────────────────────────────────────────────────────
// ISP OTP Platform — TypeScript Type Definitions
// ──────────────────────────────────────────────────────────────

export type UserRole = "customer" | "technician" | "staff" | "admin" | "super_admin";
export type UserStatus = "active" | "inactive" | "suspended" | "pending_verification" | "locked";
export type OTPChannel = "sms" | "email" | "authenticator";
export type OTPStatus = "pending" | "verified" | "expired" | "revoked" | "failed";
export type OTPType = "numeric_4" | "numeric_6" | "numeric_8" | "alphanumeric_6" | "alphanumeric_8";

// ── Auth ─────────────────────────────────────────────────────

export interface LoginInitiateRequest {
  identifier: string;
  password: string;
  channel: OTPChannel;
}

export interface LoginInitiateResponse {
  otp_request_id: string;
  channel: OTPChannel;
  destination: string;
  expires_in_seconds: number;
  max_attempts: number;
  message: string;
}

export interface LoginVerifyRequest {
  otp_request_id: string;
  otp_code: string;
  user_id: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user_id: string;
  role: UserRole;
}

// ── User ─────────────────────────────────────────────────────

export interface User {
  id: string;
  email: string;
  phone?: string;
  first_name: string;
  last_name: string;
  status: UserStatus;
  role?: string;
  email_verified: boolean;
  phone_verified: boolean;
  customer_id?: string;
  service_plan?: string;
  service_area?: string;
  created_at: string;
  last_login_at?: string;
  timezone: string;
  language: string;
}

// ── OTP ──────────────────────────────────────────────────────

export interface OTPRequest {
  otp_request_id: string;
  channel: OTPChannel;
  destination: string;
  expires_at: string;
  expires_in_seconds: number;
  message: string;
}

export interface OTPVerifyResponse {
  verified: boolean;
  otp_request_id: string;
  purpose: string;
  verified_at: string;
}

export interface OTPStatus_Response {
  otp_request_id: string;
  status: OTPStatus;
  channel: OTPChannel;
  purpose: string;
  created_at: string;
  expires_at: string;
  attempt_count: number;
  max_attempts: number;
  resend_count: number;
  max_resends: number;
  verified_at?: string;
}

// ── Admin Dashboard ───────────────────────────────────────────

export interface DashboardStats {
  users: {
    total: number;
    active: number;
    locked: number;
  };
  otp: {
    generated_24h: number;
    verified_24h: number;
    success_rate_24h: number;
  };
  security: {
    failed_attempts_24h: number;
  };
  delivery: {
    sms_sent_24h: number;
    email_sent_24h: number;
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

// ── Session ──────────────────────────────────────────────────

export interface Session {
  id: string;
  ip_address?: string;
  user_agent?: string;
  created_at: string;
  last_activity_at: string;
  expires_at: string;
}

// ── Device ───────────────────────────────────────────────────

export interface Device {
  id: string;
  device_name?: string;
  device_type?: string;
  os?: string;
  browser?: string;
  status: "trusted" | "untrusted" | "blocked";
  last_seen_at?: string;
}

// ── Notification ─────────────────────────────────────────────

export interface Notification {
  id: string;
  title: string;
  body: string;
  category: string;
  is_read: boolean;
  created_at: string;
}

// ── Audit Log ────────────────────────────────────────────────

export interface AuditLog {
  id: string;
  user_id?: string;
  action: string;
  resource?: string;
  resource_id?: string;
  outcome: "success" | "failure";
  ip_address?: string;
  created_at: string;
}

// ── Reports ──────────────────────────────────────────────────

export interface OTPAnalytics {
  period_days: number;
  otp: {
    total: number;
    verified: number;
    expired: number;
    failed: number;
    success_rate: number;
  };
  sms: {
    total: number;
    delivered: number;
    delivery_rate: number;
  };
  email: {
    total: number;
    delivered: number;
    delivery_rate: number;
  };
}

// ── API Error ────────────────────────────────────────────────

export interface APIError {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}
