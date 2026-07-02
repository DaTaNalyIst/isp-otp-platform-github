/**
 * Customer Dashboard
 */
import { useAuthStore } from "../../store/authStore";
import { useQuery } from "@tanstack/react-query";
import { notificationsAPI, sessionsAPI, devicesAPI } from "../../services/api";
import { ShieldCheckIcon, DevicePhoneMobileIcon, ClockIcon, BellIcon } from "@heroicons/react/24/outline";

export default function CustomerDashboard() {
  const { user } = useAuthStore();
  const { data: notifData } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => notificationsAPI.list({ unread_only: true, page_size: 5 } as any),
  });
  const { data: sessionData } = useQuery({
    queryKey: ["sessions"],
    queryFn: sessionsAPI.list,
  });
  const { data: deviceData } = useQuery({
    queryKey: ["devices"],
    queryFn: devicesAPI.list,
  });

  const cards = [
    { label: "Active Sessions", value: sessionData?.sessions?.length ?? 0, icon: ClockIcon, color: "bg-blue-50 text-blue-600" },
    { label: "Registered Devices", value: deviceData?.devices?.length ?? 0, icon: DevicePhoneMobileIcon, color: "bg-violet-50 text-violet-600" },
    { label: "Unread Notifications", value: notifData?.unread_count ?? 0, icon: BellIcon, color: "bg-amber-50 text-amber-600" },
    { label: "Account Status", value: user?.status === "active" ? "Active ✓" : user?.status ?? "—", icon: ShieldCheckIcon, color: "bg-emerald-50 text-emerald-600" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Welcome back, {user?.first_name}!</h1>
        <p className="text-slate-500 text-sm mt-0.5">Customer ID: {user?.customer_id}</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="bg-white rounded-xl border border-slate-200 p-4">
            <div className={`w-9 h-9 rounded-lg flex items-center justify-center mb-3 ${color}`}>
              <Icon className="w-5 h-5" />
            </div>
            <p className="text-xl font-bold text-slate-900">{value}</p>
            <p className="text-xs text-slate-500 mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      {notifData?.items && notifData.items.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Recent Notifications</h2>
          <div className="space-y-2">
            {notifData.items.slice(0, 5).map((n) => (
              <div key={n.id} className={`flex items-start gap-3 p-3 rounded-lg ${n.is_read ? "bg-slate-50" : "bg-blue-50"}`}>
                <span className="text-base mt-0.5">{n.category === "security" ? "🔐" : n.category === "otp" ? "📱" : "ℹ️"}</span>
                <div>
                  <p className="text-sm font-medium text-slate-800">{n.title}</p>
                  <p className="text-xs text-slate-500">{n.body}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="bg-gradient-to-r from-blue-600 to-blue-700 rounded-xl p-5 text-white">
        <h2 className="font-semibold mb-1">Account Security</h2>
        <div className="grid grid-cols-2 gap-3 mt-3">
          <div className="bg-white/10 rounded-lg p-3">
            <p className="text-xs text-blue-100">Email</p>
            <p className="text-sm font-medium">{user?.email_verified ? "✓ Verified" : "✗ Unverified"}</p>
          </div>
          <div className="bg-white/10 rounded-lg p-3">
            <p className="text-xs text-blue-100">Phone</p>
            <p className="text-sm font-medium">{user?.phone_verified ? "✓ Verified" : "✗ Unverified"}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
