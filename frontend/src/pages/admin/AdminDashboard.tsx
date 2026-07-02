/**
 * Admin Dashboard — real-time stats, charts, recent activity.
 */
import { useQuery } from "@tanstack/react-query";
import {
  Chart as ChartJS, CategoryScale, LinearScale, BarElement,
  Title, Tooltip, Legend, ArcElement, LineElement, PointElement,
} from "chart.js";
import { Bar, Doughnut } from "react-chartjs-2";
import { adminAPI, reportsAPI } from "../../services/api";
import type { DashboardStats, OTPAnalytics } from "../../types";

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend, ArcElement, LineElement, PointElement);

// ── Stat Card ─────────────────────────────────────────────────

function StatCard({
  label, value, sub, color, icon,
}: {
  label: string; value: string | number; sub?: string; color: string; icon: string;
}) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 flex items-start gap-4">
      <div className={`w-11 h-11 rounded-xl flex items-center justify-center text-xl flex-shrink-0 ${color}`}>
        {icon}
      </div>
      <div>
        <p className="text-sm text-slate-500 font-medium">{label}</p>
        <p className="text-2xl font-bold text-slate-900 mt-0.5">{value?.toLocaleString()}</p>
        {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
      </div>
    </div>
  );
}

// ── Loading Skeleton ──────────────────────────────────────────

function Skeleton({ className = "" }) {
  return <div className={`animate-pulse bg-slate-200 rounded-lg ${className}`} />;
}

// ── Dashboard ─────────────────────────────────────────────────

export default function AdminDashboard() {
  const { data: stats, isLoading: statsLoading } = useQuery<DashboardStats>({
    queryKey: ["admin-dashboard"],
    queryFn: adminAPI.dashboard,
    refetchInterval: 30_000,
  });

  const { data: analytics, isLoading: analyticsLoading } = useQuery<OTPAnalytics>({
    queryKey: ["otp-analytics", 7],
    queryFn: () => reportsAPI.otpAnalytics(7),
    refetchInterval: 60_000,
  });

  const otpDonutData = {
    labels: ["Verified", "Expired", "Failed", "Pending"],
    datasets: [{
      data: [
        analytics?.otp.verified ?? 0,
        analytics?.otp.expired ?? 0,
        analytics?.otp.failed ?? 0,
        (analytics?.otp.total ?? 0) - (analytics?.otp.verified ?? 0) - (analytics?.otp.expired ?? 0) - (analytics?.otp.failed ?? 0),
      ],
      backgroundColor: ["#22c55e", "#f59e0b", "#ef4444", "#94a3b8"],
      borderWidth: 0,
    }],
  };

  const deliveryBarData = {
    labels: ["SMS Sent", "Email Sent"],
    datasets: [{
      label: "Messages (24h)",
      data: [stats?.delivery.sms_sent_24h ?? 0, stats?.delivery.email_sent_24h ?? 0],
      backgroundColor: ["#3b82f6", "#8b5cf6"],
      borderRadius: 6,
    }],
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
        <p className="text-slate-500 text-sm mt-1">Real-time platform overview</p>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {statsLoading ? (
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />)
        ) : (
          <>
            <StatCard
              label="Total Users"
              value={stats?.users.total ?? 0}
              sub={`${stats?.users.active ?? 0} active`}
              color="bg-blue-50"
              icon="👥"
            />
            <StatCard
              label="OTPs Generated"
              value={stats?.otp.generated_24h ?? 0}
              sub="Last 24 hours"
              color="bg-emerald-50"
              icon="🔐"
            />
            <StatCard
              label="OTP Success Rate"
              value={`${stats?.otp.success_rate_24h ?? 0}%`}
              sub="Verified / Generated"
              color="bg-violet-50"
              icon="✅"
            />
            <StatCard
              label="Failed Attempts"
              value={stats?.security.failed_attempts_24h ?? 0}
              sub="Last 24 hours"
              color={`${(stats?.security.failed_attempts_24h ?? 0) > 100 ? "bg-red-50" : "bg-amber-50"}`}
              icon="⚠️"
            />
          </>
        )}
      </div>

      {/* User status banner */}
      {!statsLoading && (stats?.users.locked ?? 0) > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-center gap-3">
          <span className="text-red-500 text-lg">🔒</span>
          <div>
            <p className="text-sm font-semibold text-red-800">
              {stats?.users.locked} account{(stats?.users.locked ?? 0) > 1 ? "s" : ""} locked
            </p>
            <p className="text-xs text-red-600">Review locked accounts in the Users section.</p>
          </div>
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* OTP Status Donut */}
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">OTP Status (7 days)</h2>
          {analyticsLoading ? (
            <Skeleton className="h-48" />
          ) : (
            <div className="h-48 flex items-center justify-center">
              <Doughnut
                data={otpDonutData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: "right" } },
                  cutout: "65%",
                }}
              />
            </div>
          )}
        </div>

        {/* Delivery Bar Chart */}
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">Delivery (24h)</h2>
          {statsLoading ? (
            <Skeleton className="h-48" />
          ) : (
            <div className="h-48">
              <Bar
                data={deliveryBarData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { display: false } },
                  scales: { y: { beginAtZero: true, grid: { color: "#f1f5f9" } } },
                }}
              />
            </div>
          )}
        </div>
      </div>

      {/* Analytics Summary */}
      {analytics && (
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">7-Day Analytics Summary</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            {[
              { label: "OTP Total", value: analytics.otp.total },
              { label: "Verified", value: analytics.otp.verified },
              { label: "Expired", value: analytics.otp.expired },
              { label: "SMS Delivery", value: `${analytics.sms.delivery_rate}%` },
              { label: "Email Delivery", value: `${analytics.email.delivery_rate}%` },
              { label: "OTP Success", value: `${analytics.otp.success_rate}%` },
            ].map(({ label, value }) => (
              <div key={label} className="text-center p-3 bg-slate-50 rounded-lg">
                <p className="text-lg font-bold text-slate-900">{value}</p>
                <p className="text-xs text-slate-500 mt-1">{label}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
