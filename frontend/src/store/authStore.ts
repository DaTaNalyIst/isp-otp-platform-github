/**
 * Zustand Auth Store — manages authentication state across the app.
 */
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import type { User, TokenResponse, LoginInitiateResponse } from "../types";
import { authAPI, userAPI, setTokens, clearTokens } from "../services/api";

interface AuthState {
  // State
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  pendingOtpRequestId: string | null;
  pendingUserId: string | null;
  pendingDestination: string | null;
  pendingChannel: string | null;

  // Actions
  initiateLogin: (identifier: string, password: string, channel: string) =>
    Promise<LoginInitiateResponse>;
  completeLogin: (otpCode: string) => Promise<void>;
  logout: () => Promise<void>;
  loadUser: () => Promise<void>;
  setTokens: (tokens: TokenResponse) => void;
  clearPendingOtp: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      isLoading: false,
      pendingOtpRequestId: null,
      pendingUserId: null,
      pendingDestination: null,
      pendingChannel: null,

      setTokens: (tokens: TokenResponse) => {
        setTokens(tokens.access_token, tokens.refresh_token);
        set({
          accessToken: tokens.access_token,
          refreshToken: tokens.refresh_token,
          isAuthenticated: true,
        });
      },

      initiateLogin: async (identifier, password, channel) => {
        set({ isLoading: true });
        try {
          const response = await authAPI.initiateLogin({ identifier, password, channel: channel as any });
          set({
            pendingOtpRequestId: response.otp_request_id,
            pendingDestination: response.destination,
            pendingChannel: response.channel,
            // Note: user_id not returned here — it comes from token after verify
          });
          return response;
        } finally {
          set({ isLoading: false });
        }
      },

      completeLogin: async (otpCode: string) => {
        const { pendingOtpRequestId, pendingUserId } = get();
        if (!pendingOtpRequestId) throw new Error("No pending OTP request");

        set({ isLoading: true });
        try {
          // Note: user_id is needed — in practice, store it from initiate or derive from pending
          const tokens = await authAPI.verifyLogin({
            otp_request_id: pendingOtpRequestId,
            otp_code: otpCode,
            user_id: pendingUserId || "",
          });

          setTokens(tokens.access_token, tokens.refresh_token);
          set({
            accessToken: tokens.access_token,
            refreshToken: tokens.refresh_token,
            isAuthenticated: true,
            pendingOtpRequestId: null,
            pendingUserId: null,
          });

          // Load full user profile
          const user = await userAPI.me();
          set({ user });
        } finally {
          set({ isLoading: false });
        }
      },

      logout: async () => {
        try {
          const { accessToken, refreshToken } = get();
          // Extract JTI from access token (decode without verify for local use)
          if (accessToken) {
            const [, payload] = accessToken.split(".");
            const claims = JSON.parse(atob(payload));
            await authAPI.logout(claims.jti, refreshToken || undefined);
          }
        } catch {
          // Continue even if server logout fails
        } finally {
          clearTokens();
          set({
            user: null,
            accessToken: null,
            refreshToken: null,
            isAuthenticated: false,
            pendingOtpRequestId: null,
          });
        }
      },

      loadUser: async () => {
        const { isAuthenticated } = get();
        if (!isAuthenticated) return;
        try {
          const user = await userAPI.me();
          set({ user });
        } catch {
          // Token may be expired — logout
          get().logout();
        }
      },

      clearPendingOtp: () => {
        set({
          pendingOtpRequestId: null,
          pendingUserId: null,
          pendingDestination: null,
          pendingChannel: null,
        });
      },
    }),
    {
      name: "isp-auth",
      storage: createJSONStorage(() => sessionStorage), // Use session for security
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        isAuthenticated: state.isAuthenticated,
        user: state.user,
      }),
    }
  )
);
