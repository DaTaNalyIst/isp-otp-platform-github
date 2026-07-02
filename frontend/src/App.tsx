/**
 * ISP OTP Platform — Root Application
 * React Router v6 with role-based protected routes.
 */
import { useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, Outlet } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "react-hot-toast";
import { useAuthStore } from "./store/authStore";
import { loadStoredRefreshToken } from "./services/api";

// Layouts
import AdminLayout from "./components/layout/AdminLayout";
import CustomerLayout from "./components/layout/CustomerLayout";
import AuthLayout from "./components/layout/AuthLayout";

// Auth Pages
import LoginPage from "./pages/auth/LoginPage";
import OTPVerifyPage from "./pages/auth/OTPVerifyPage";
import RegisterPage from "./pages/auth/RegisterPage";

// Customer Pages
import CustomerDashboard from "./pages/customer/CustomerDashboard";
import CustomerDevices from "./pages/customer/CustomerDevices";
import CustomerSessions from "./pages/customer/CustomerSessions";
import CustomerProfile from "./pages/customer/CustomerProfile";

// Admin Pages
import AdminDashboard from "./pages/admin/AdminDashboard";
import AdminUsers from "./pages/admin/AdminUsers";
import AdminOTPLogs from "./pages/admin/AdminOTPLogs";
import AdminAuditLogs from "./pages/admin/AdminAuditLogs";
import AdminReports from "./pages/admin/AdminReports";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 30,  // 30 seconds
      retry: (failureCount, error: any) => {
        if (error?.response?.status === 401) return false;
        return failureCount < 2;
      },
    },
  },
});

// ── Protected Route ──────────────────────────────────────────

function ProtectedRoute({ requiredRoles }: { requiredRoles?: string[] }) {
  const { isAuthenticated, user } = useAuthStore();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (requiredRoles && user && !requiredRoles.includes(user.role || "")) {
    return <Navigate to="/403" replace />;
  }
  return <Outlet />;
}

// ── App ───────────────────────────────────────────────────────

export default function App() {
  const { loadUser, isAuthenticated } = useAuthStore();

  useEffect(() => {
    loadStoredRefreshToken();
    if (isAuthenticated) loadUser();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Auth routes */}
          <Route element={<AuthLayout />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/login/verify" element={<OTPVerifyPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>

          {/* Customer portal */}
          <Route element={<ProtectedRoute />}>
            <Route element={<CustomerLayout />}>
              <Route path="/" element={<CustomerDashboard />} />
              <Route path="/devices" element={<CustomerDevices />} />
              <Route path="/sessions" element={<CustomerSessions />} />
              <Route path="/profile" element={<CustomerProfile />} />
            </Route>
          </Route>

          {/* Admin portal */}
          <Route element={<ProtectedRoute requiredRoles={["admin", "super_admin"]} />}>
            <Route element={<AdminLayout />}>
              <Route path="/admin" element={<AdminDashboard />} />
              <Route path="/admin/users" element={<AdminUsers />} />
              <Route path="/admin/otp-logs" element={<AdminOTPLogs />} />
              <Route path="/admin/audit-logs" element={<AdminAuditLogs />} />
              <Route path="/admin/reports" element={<AdminReports />} />
            </Route>
          </Route>

          {/* Fallbacks */}
          <Route path="/403" element={<div className="flex items-center justify-center h-screen text-gray-600">403 — Access Denied</div>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 4000,
          style: { background: "#1e293b", color: "#f1f5f9", borderRadius: "8px" },
          success: { iconTheme: { primary: "#22c55e", secondary: "#fff" } },
          error: { iconTheme: { primary: "#ef4444", secondary: "#fff" } },
        }}
      />
    </QueryClientProvider>
  );
}
