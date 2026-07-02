/**
 * Admin OTP Logs Page
 */
export default function AdminOTPLogs() {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">OTP Logs</h1>
        <p className="text-slate-500 text-sm mt-0.5">All OTP generation and verification events</p>
      </div>
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400 text-sm">
        OTP logs table — connect to <code className="bg-slate-100 px-1 rounded">/api/v1/admin/sms-logs</code> and <code className="bg-slate-100 px-1 rounded">/api/v1/admin/audit-logs</code>
      </div>
    </div>
  );
}
