/**
 * Auth Layout — centered card layout for login/register pages.
 */
import { Outlet } from "react-router-dom";

export default function AuthLayout() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 flex items-center justify-center px-4 py-12">
      <Outlet />
    </div>
  );
}
