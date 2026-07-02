/**
 * Customer Devices Page
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { devicesAPI } from "../../services/api";
import toast from "react-hot-toast";
import { DevicePhoneMobileIcon, ShieldCheckIcon, TrashIcon } from "@heroicons/react/24/outline";

export default function CustomerDevices() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["devices"], queryFn: devicesAPI.list });

  const trustMut = useMutation({
    mutationFn: (id: string) => devicesAPI.trust(id),
    onSuccess: () => { toast.success("Device trusted!"); qc.invalidateQueries({ queryKey: ["devices"] }); },
    onError: () => toast.error("Failed to trust device."),
  });

  const removeMut = useMutation({
    mutationFn: (id: string) => devicesAPI.remove(id),
    onSuccess: () => { toast.success("Device removed."); qc.invalidateQueries({ queryKey: ["devices"] }); },
    onError: () => toast.error("Failed to remove device."),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">My Devices</h1>
        <p className="text-slate-500 text-sm mt-0.5">Manage your registered and trusted devices</p>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[1,2].map(i => <div key={i} className="h-20 bg-slate-100 animate-pulse rounded-xl" />)}
        </div>
      ) : data?.devices?.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center">
          <DevicePhoneMobileIcon className="w-10 h-10 text-slate-300 mx-auto mb-2" />
          <p className="text-slate-500 text-sm">No devices registered yet.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {data?.devices?.map((device) => (
            <div key={device.id} className="bg-white rounded-xl border border-slate-200 p-4 flex items-center gap-4">
              <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${
                device.status === "trusted" ? "bg-emerald-50" : "bg-slate-50"}`}>
                <DevicePhoneMobileIcon className={`w-5 h-5 ${device.status === "trusted" ? "text-emerald-600" : "text-slate-400"}`} />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-slate-900">{device.device_name || `${device.device_type || "Unknown"} Device`}</p>
                <p className="text-xs text-slate-400">{device.os} · {device.browser}</p>
                <p className="text-xs text-slate-400">Last seen: {device.last_seen_at ? new Date(device.last_seen_at).toLocaleString() : "Never"}</p>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <span className={`text-xs font-medium px-2 py-1 rounded-full ${
                  device.status === "trusted" ? "bg-emerald-100 text-emerald-700" :
                  device.status === "blocked" ? "bg-red-100 text-red-700" :
                  "bg-slate-100 text-slate-600"}`}>
                  {device.status}
                </span>
                {device.status !== "trusted" && (
                  <button
                    onClick={() => trustMut.mutate(device.id)}
                    disabled={trustMut.isPending}
                    className="p-1.5 text-emerald-600 hover:bg-emerald-50 rounded-lg transition">
                    <ShieldCheckIcon className="w-4 h-4" />
                  </button>
                )}
                <button
                  onClick={() => removeMut.mutate(device.id)}
                  disabled={removeMut.isPending}
                  className="p-1.5 text-red-400 hover:bg-red-50 rounded-lg transition">
                  <TrashIcon className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
