/**
 * API Service Layer
 * - Axios instance with auth interceptors
 * - Automatic JWT refresh on 401
 * - Structured error handling
 */
import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from "axios";
import type {
  LoginInitiateRequest,
  LoginInitiateResponse,
  LoginVerifyRequest,
  TokenResponse,
  User,
  OTPAnalytics,
  DashboardStats,
  PaginatedResponse,
  AuditLog,
  OTPRequest,
  Session,
  Device,
  Notification,
  APIError,
} from "../types";

const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

// ──────────────────────────────────────────────────────────────
// AUTH STORE (minimal — Zustand handles full state)
// ──────────────────────────────────────────────────────────────

let _accessToken: string | null = null;
let _refreshToken: string | null = null;
let _isRefreshing = false;
let _refreshQueue: Array<(token: string) => void> = [];

export function setTokens(access: string, refresh: string) {
  _accessToken = access;
  _refreshToken = refresh;
  localStorage.setItem("refresh_token", refresh);
}

export function clearTokens() {
  _accessToken = null;
  _refreshToken = null;
  localStorage.removeItem("refresh_token");
}

export function loadStoredRefreshToken() {
  _refreshToken = localStorage.getItem("refresh_token");
}

// ──────────────────────────────────────────────────────────────
// AXIOS INSTANCE
// ──────────────────────────────────────────────────────────────

const api: AxiosInstance = axios.create({
  baseURL: API_BASE,
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
    "Accept": "application/json",
  },
});

// Request interceptor — inject Bearer token
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (_accessToken) {
    config.headers.Authorization = `Bearer ${_accessToken}`;
  }
  // Device fingerprint header (set once at app init)
  const fp = sessionStorage.getItem("device_fingerprint");
  if (fp) {
    config.headers["X-Device-Fingerprint"] = fp;
  }
  return config;
});

// Response interceptor — handle 401 with token refresh
api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<APIError>) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

    if (error.response?.status === 401 && !original._retry && _refreshToken) {
      if (_isRefreshing) {
        // Queue this request until refresh completes
        return new Promise((resolve) => {
          _refreshQueue.push((token) => {
            original.headers.Authorization = `Bearer ${token}`;
            resolve(api(original));
          });
        });
      }

      original._retry = true;
      _isRefreshing = true;

      try {
        const resp = await axios.post(`${API_BASE}/auth/refresh`, {
          refresh_token: _refreshToken,
        });
        const { access_token, refresh_token } = resp.data as TokenResponse;
        setTokens(access_token, refresh_token);
        _refreshQueue.forEach((cb) => cb(access_token));
        _refreshQueue = [];
        original.headers.Authorization = `Bearer ${access_token}`;
        return api(original);
      } catch {
        clearTokens();
        window.location.href = "/login";
      } finally {
        _isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

// ──────────────────────────────────────────────────────────────
// AUTH API
// ──────────────────────────────────────────────────────────────

export const authAPI = {
  initiateLogin: (data: LoginInitiateRequest) =>
    api.post<LoginInitiateResponse>("/auth/login/initiate", data).then((r) => r.data),

  verifyLogin: (data: LoginVerifyRequest) =>
    api.post<TokenResponse>("/auth/login/verify", data).then((r) => r.data),

  refresh: (refreshToken: string) =>
    api.post<TokenResponse>("/auth/refresh", { refresh_token: refreshToken }).then((r) => r.data),

  logout: (jti: string, refreshToken?: string) =>
    api.post("/auth/logout", { jti, refresh_token: refreshToken }),

  logoutAll: () => api.post("/auth/logout/all"),
};

// ──────────────────────────────────────────────────────────────
// USER API
// ──────────────────────────────────────────────────────────────

export const userAPI = {
  me: () => api.get<User>("/users/me").then((r) => r.data),
  updateMe: (data: Partial<User>) =>
    api.patch<User>("/users/me", data).then((r) => r.data),
  changePassword: (data: { current_password: string; new_password: string; confirm_password: string }) =>
    api.post("/users/me/change-password", data),
  register: (data: Partial<User> & { password: string }) =>
    api.post<User>("/users/register", data).then((r) => r.data),
};

// ──────────────────────────────────────────────────────────────
// OTP API
// ──────────────────────────────────────────────────────────────

export const otpAPI = {
  generate: (channel: string, purpose: string, otpType?: string) =>
    api.post<OTPRequest>("/otp/generate", { channel, purpose, otp_type: otpType }).then((r) => r.data),
  verify: (otpRequestId: string, otpCode: string) =>
    api.post("/otp/verify", { otp_request_id: otpRequestId, otp_code: otpCode }).then((r) => r.data),
  resend: (otpRequestId: string) =>
    api.post("/otp/resend", { otp_request_id: otpRequestId }).then((r) => r.data),
  status: (otpRequestId: string) =>
    api.get(`/otp/${otpRequestId}`).then((r) => r.data),
};

// ──────────────────────────────────────────────────────────────
// ADMIN API
// ──────────────────────────────────────────────────────────────

export const adminAPI = {
  dashboard: () => api.get<DashboardStats>("/admin/dashboard").then((r) => r.data),
  listUsers: (params?: { page?: number; page_size?: number; status?: string; search?: string }) =>
    api.get<PaginatedResponse<User>>("/admin/users", { params }).then((r) => r.data),
  lockUser: (userId: string, reason: string) =>
    api.post(`/admin/users/${userId}/lock`, null, { params: { reason } }),
  unlockUser: (userId: string) =>
    api.post(`/admin/users/${userId}/unlock`),
  auditLogs: (params?: { page?: number; action?: string; user_id?: string }) =>
    api.get<PaginatedResponse<AuditLog>>("/admin/audit-logs", { params }).then((r) => r.data),
  smsLogs: (params?: { page?: number; status?: string }) =>
    api.get("/admin/sms-logs", { params }).then((r) => r.data),
};

// ──────────────────────────────────────────────────────────────
// SESSIONS API
// ──────────────────────────────────────────────────────────────

export const sessionsAPI = {
  list: () => api.get<{ sessions: Session[] }>("/sessions/").then((r) => r.data),
  revoke: (sessionId: string) => api.delete(`/sessions/${sessionId}`),
};

// ──────────────────────────────────────────────────────────────
// DEVICES API
// ──────────────────────────────────────────────────────────────

export const devicesAPI = {
  list: () => api.get<{ devices: Device[] }>("/devices/").then((r) => r.data),
  register: (data: Partial<Device> & { fingerprint_components?: Record<string, string> }) =>
    api.post("/devices/register", data).then((r) => r.data),
  trust: (deviceId: string) => api.post(`/devices/${deviceId}/trust`).then((r) => r.data),
  remove: (deviceId: string) => api.delete(`/devices/${deviceId}`),
};

// ──────────────────────────────────────────────────────────────
// NOTIFICATIONS API
// ──────────────────────────────────────────────────────────────

export const notificationsAPI = {
  list: (params?: { page?: number; unread_only?: boolean }) =>
    api.get<{ items: Notification[]; total: number; unread_count: number }>("/notifications/", { params }).then((r) => r.data),
  markRead: (id: string) => api.post(`/notifications/${id}/read`),
  markAllRead: () => api.post("/notifications/read-all"),
};

// ──────────────────────────────────────────────────────────────
// REPORTS API
// ──────────────────────────────────────────────────────────────

export const reportsAPI = {
  otpAnalytics: (days: number = 7) =>
    api.get<OTPAnalytics>("/reports/otp-analytics", { params: { days } }).then((r) => r.data),
  security: (days: number = 7) =>
    api.get("/reports/security", { params: { days } }).then((r) => r.data),
};

export default api;
