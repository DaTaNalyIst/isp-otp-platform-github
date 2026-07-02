/**
 * Admin Reports Page
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { reportsAPI } from "../../services/api";
import { Doughnut } from "react-chartjs-2";
import { Chart as ChartJS, ArcElement, Tooltip, Legend } from "chart.js";
ChartJS.register(ArcElement, Tooltip, Legend);

export default function AdminReports() {
  const [days, setDays] = useState(7);
  const { data, isLoading } = useQuery({
    queryKey: ["otp-analytics", days],
    queryFn: () => reportsAPI.otpAnalytics(days),
  });
  const { data: secData } = useQuery({
    queryKey: ["security-report", days],
    queryFn: () => reportsAPI.security(days),
  });

  const metrics = data ? [
    { label: "OTP Generated", value: data.otp.total, color: "text-blue-600" },
    { label: "OTP Verified", value: data.otp.verified, color: "text-emerald-600" },
    { label: "OTP Expired", value: data.otp.expired, color: "text-amber-600" },
    { label: "OTP Failed", value: data.otp.failed, color: "text-red-600" },
    { label: "SMS Sent", value: data.sms.total, color: "text-violet-600" },
    { label: "Email Sent", value: data.email.total, color: "text-pink-600" },
  ] : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Reports</h1>
          <p className="text-slate-500 text-sm mt-0.5">OTP and security analytics</p>
        </div>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))}
          className="px-3 py-2 border border-slate-200 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500">
          {[1,7,14,30,90].map(d => <option key={d} value={d}>Last {d} day{d>1?"s":""}</option>)}
        </select>
      </div>

      {/* OTP metrics grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
        {isLoading ? (
          Array.from({length:6}).map((_,i) => <div key={i} className="h-20 bg-slate-100 animate-pulse rounded-xl" />)
        ) : metrics.map(({ label, value, color }) => (
          <div key={label} className="bg-white rounded-xl border border-slate-200 p-4 text-center">
            <p className={`text-2xl font-bold ${color}`}>{value?.toLocaleString()}</p>
            <p className="text-xs text-slate-500 mt-1">{label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* OTP Donut */}
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">OTP Outcome Distribution</h2>
          {data && (
            <div className="h-52 flex items-center justify-center">
              <Doughnut
                data={{
                  labels: ["Verified","Expired","Failed"],
                  datasets: [{ data: [data.otp.verified, data.otp.expired, data.otp.failed], backgroundColor: ["#22c55e","#f59e0b","#ef4444"], borderWidth: 0 }],
                }}
                options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "right" } }, cutout: "60%" }}
              />
            </div>
          )}
        </div>

        {/* Delivery rates */}
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">Delivery Rates</h2>
          {data && (
            <div className="space-y-4 pt-2">
              {[
                { label: "OTP Success Rate", rate: data.otp.success_rate, color: "bg-emerald-500" },
                { label: "SMS Delivery Rate", rate: data.sms.delivery_rate, color: "bg-blue-500" },
                { label: "Email Delivery Rate", rate: data.email.delivery_rate, color: "bg-violet-500" },
              ].map(({ label, rate, color }) => (
                <div key={label}>
                  <div className="flex justify-between text-sm mb-1.5">
                    <span className="text-slate-600 font-medium">{label}</span>
                    <span className="font-bold text-slate-900">{rate}%</span>
                  </div>
                  <div className="h-2.5 bg-slate-100 rounded-full overflow-hidden">
                    <div className={`h-full ${color} rounded-full transition-all duration-700`} style={{ width: `${rate}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Security metrics */}
      {secData && (
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-base font-semibold text-slate-800 mb-4">Security Overview</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            {[
              { label: "Failed OTP Attempts", value: secData.failed_otp_attempts, alert: secData.failed_otp_attempts > 100 },
              { label: "Login Attempts", value: secData.login_attempts },
              { label: "Login Failure Rate", value: `${secData.login_failure_rate}%`, alert: secData.login_failure_rate > 20 },
            ].map(({ label, value, alert }) => (
              <div key={label} className={`p-4 rounded-xl border ${alert ? "border-red-200 bg-red-50" : "border-slate-200 bg-slate-50"}`}>
                <p className={`text-2xl font-bold ${alert ? "text-red-700" : "text-slate-900"}`}>{value}</p>
                <p className={`text-xs mt-1 ${alert ? "text-red-600" : "text-slate-500"}`}>{label}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
