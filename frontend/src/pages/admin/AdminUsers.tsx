/**
 * Admin Users Management Page
 */
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { adminAPI } from "../../services/api";
import toast from "react-hot-toast";
import { MagnifyingGlassIcon, LockClosedIcon, LockOpenIcon } from "@heroicons/react/24/outline";

export default function AdminUsers() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["admin-users", page, search, statusFilter],
    queryFn: () => adminAPI.listUsers({ page, page_size: 20, search: search || undefined, status: statusFilter || undefined }),
    placeholderData: (prev) => prev,
  });

  const lockMut = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => adminAPI.lockUser(id, reason),
    onSuccess: () => { toast.success("User locked."); qc.invalidateQueries({ queryKey: ["admin-users"] }); },
  });

  const unlockMut = useMutation({
    mutationFn: (id: string) => adminAPI.unlockUser(id),
    onSuccess: () => { toast.success("User unlocked."); qc.invalidateQueries({ queryKey: ["admin-users"] }); },
  });

  const statusColors: Record<string, string> = {
    active: "bg-green-100 text-green-700",
    locked: "bg-red-100 text-red-700",
    suspended: "bg-orange-100 text-orange-700",
    inactive: "bg-slate-100 text-slate-600",
    pending_verification: "bg-yellow-100 text-yellow-700",
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Users</h1>
          <p className="text-slate-500 text-sm mt-0.5">{data?.total?.toLocaleString() ?? "—"} total users</p>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-48">
          <MagnifyingGlassIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search email or name..."
            className="w-full pl-9 pr-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
        >
          <option value="">All statuses</option>
          {["active","locked","suspended","inactive","pending_verification"].map(s => (
            <option key={s} value={s}>{s.replace(/_/g," ")}</option>
          ))}
        </select>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50">
                {["Name","Email","Customer ID","Status","Last Login","Actions"].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i}><td colSpan={6} className="px-4 py-3"><div className="h-5 bg-slate-100 animate-pulse rounded" /></td></tr>
                ))
              ) : data?.items?.map((user) => (
                <tr key={user.id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3 font-medium text-slate-900">{user.first_name} {user.last_name}</td>
                  <td className="px-4 py-3 text-slate-600">{user.email}</td>
                  <td className="px-4 py-3 text-slate-500 font-mono text-xs">{user.customer_id || "—"}</td>
                  <td className="px-4 py-3">
                    <span className={`text-xs font-medium px-2 py-1 rounded-full ${statusColors[user.status] || "bg-slate-100 text-slate-600"}`}>
                      {user.status.replace(/_/g," ")}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-500 text-xs">
                    {user.last_login_at ? new Date(user.last_login_at).toLocaleDateString() : "Never"}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1">
                      {user.status === "locked" ? (
                        <button
                          onClick={() => unlockMut.mutate(user.id)}
                          disabled={unlockMut.isPending}
                          title="Unlock user"
                          className="p-1.5 text-emerald-600 hover:bg-emerald-50 rounded-lg transition">
                          <LockOpenIcon className="w-4 h-4" />
                        </button>
                      ) : (
                        <button
                          onClick={() => {
                            const reason = prompt("Reason for locking:");
                            if (reason) lockMut.mutate({ id: user.id, reason });
                          }}
                          disabled={lockMut.isPending}
                          title="Lock user"
                          className="p-1.5 text-red-400 hover:bg-red-50 rounded-lg transition">
                          <LockClosedIcon className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {data && data.pages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100">
            <p className="text-sm text-slate-500">Page {page} of {data.pages}</p>
            <div className="flex gap-2">
              <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}
                className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50 transition">
                Previous
              </button>
              <button onClick={() => setPage(p => Math.min(data.pages, p + 1))} disabled={page === data.pages}
                className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50 transition">
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
