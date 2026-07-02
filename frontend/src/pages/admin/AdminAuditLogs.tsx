/**
 * Admin Audit Logs Page
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminAPI } from "../../services/api";

export default function AdminAuditLogs() {
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["audit-logs", page],
    queryFn: () => adminAPI.auditLogs({ page }),
    placeholderData: (prev) => prev,
  });

  const outcomeColor = (outcome: string) =>
    outcome === "success" ? "text-emerald-600 bg-emerald-50" : "text-red-600 bg-red-50";

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Audit Logs</h1>
        <p className="text-slate-500 text-sm mt-0.5">Immutable record of all platform actions</p>
      </div>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50">
                {["Timestamp","Action","Resource","User","IP","Outcome"].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {isLoading ? (
                Array.from({length:8}).map((_,i) => (
                  <tr key={i}><td colSpan={6} className="px-4 py-3"><div className="h-4 bg-slate-100 animate-pulse rounded" /></td></tr>
                ))
              ) : data?.items?.map((log) => (
                <tr key={log.id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">{new Date(log.created_at).toLocaleString()}</td>
                  <td className="px-4 py-3"><code className="text-xs bg-slate-100 px-1.5 py-0.5 rounded font-mono">{log.action}</code></td>
                  <td className="px-4 py-3 text-slate-500 text-xs">{log.resource || "—"}</td>
                  <td className="px-4 py-3 text-xs text-slate-500 font-mono">{log.user_id?.slice(0,8)}...</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{log.ip_address || "—"}</td>
                  <td className="px-4 py-3">
                    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${outcomeColor(log.outcome)}`}>{log.outcome}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data && data.pages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100">
            <p className="text-sm text-slate-500">Page {page} of {data.pages} ({data.total?.toLocaleString()} total)</p>
            <div className="flex gap-2">
              <button onClick={() => setPage(p => Math.max(1,p-1))} disabled={page===1}
                className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50">Previous</button>
              <button onClick={() => setPage(p => Math.min(data.pages,p+1))} disabled={page===data.pages}
                className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50">Next</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
