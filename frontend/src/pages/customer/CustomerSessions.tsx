/**
 * Customer Sessions Page
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { sessionsAPI } from "../../services/api";
import toast from "react-hot-toast";
import { ClockIcon, XMarkIcon } from "@heroicons/react/24/outline";

export default function CustomerSessions() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["sessions"], queryFn: sessionsAPI.list });

  const revokeMut = useMutation({
    mutationFn: (id: string) => sessionsAPI.revoke(id),
    onSuccess: () => { toast.success("Session revoked."); qc.invalidateQueries({ queryKey: ["sessions"] }); },
    onError: () => toast.error("Failed to revoke session."),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Active Sessions</h1>
        <p className="text-slate-500 text-sm mt-0.5">Manage where you're logged in</p>
      </div>
      {isLoading ? (
        <div className="space-y-3">{[1,2].map(i => <div key={i} className="h-20 bg-slate-100 animate-pulse rounded-xl" />)}</div>
      ) : data?.sessions?.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center">
          <ClockIcon className="w-10 h-10 text-slate-300 mx-auto mb-2" />
          <p className="text-slate-500 text-sm">No active sessions found.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {data?.sessions?.map((session, idx) => (
            <div key={session.id} className="bg-white rounded-xl border border-slate-200 p-4 flex items-center gap-4">
              <div className="w-10 h-10 bg-blue-50 rounded-xl flex items-center justify-center flex-shrink-0">
                <ClockIcon className="w-5 h-5 text-blue-600" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-sm font-medium text-slate-900 truncate">{session.user_agent?.split(" ")[0] || "Unknown browser"}</p>
                  {idx === 0 && <span className="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded font-medium">Current</span>}
                </div>
                <p className="text-xs text-slate-400">IP: {session.ip_address || "Unknown"}</p>
                <p className="text-xs text-slate-400">Started: {new Date(session.created_at).toLocaleString()}</p>
                <p className="text-xs text-slate-400">Expires: {new Date(session.expires_at).toLocaleString()}</p>
              </div>
              {idx !== 0 && (
                <button
                  onClick={() => revokeMut.mutate(session.id)}
                  disabled={revokeMut.isPending}
                  className="p-2 text-red-400 hover:bg-red-50 rounded-lg transition flex-shrink-0">
                  <XMarkIcon className="w-4 h-4" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
