/**
 * Customer Profile Page
 */
import { useForm } from "react-hook-form";
import { useMutation } from "@tanstack/react-query";
import { useAuthStore } from "../../store/authStore";
import { userAPI } from "../../services/api";
import toast from "react-hot-toast";

export default function CustomerProfile() {
  const { user, loadUser } = useAuthStore();
  const { register, handleSubmit } = useForm({ defaultValues: { first_name: user?.first_name, last_name: user?.last_name, timezone: user?.timezone } });
  const { register: regPw, handleSubmit: handlePw, reset: resetPw, watch } = useForm<any>();

  const updateMut = useMutation({
    mutationFn: userAPI.updateMe,
    onSuccess: async () => { await loadUser(); toast.success("Profile updated."); },
    onError: () => toast.error("Update failed."),
  });

  const pwMut = useMutation({
    mutationFn: (data: any) => userAPI.changePassword(data),
    onSuccess: () => { resetPw(); toast.success("Password changed."); },
    onError: (err: any) => toast.error(err?.response?.data?.error?.message || "Password change failed."),
  });

  return (
    <div className="space-y-6 max-w-xl">
      <div>
        <h1 className="text-xl font-bold text-slate-900">My Profile</h1>
        <p className="text-slate-500 text-sm mt-0.5">Manage your account information</p>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-sm font-semibold text-slate-800 mb-4">Personal Information</h2>
        <form onSubmit={handleSubmit((d) => updateMut.mutate(d as any))} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">First name</label>
              <input {...register("first_name")} className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Last name</label>
              <input {...register("last_name")} className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Email</label>
            <input value={user?.email} disabled className="w-full px-3 py-2 border border-slate-100 rounded-lg text-sm bg-slate-50 text-slate-400" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Customer ID</label>
            <input value={user?.customer_id || ""} disabled className="w-full px-3 py-2 border border-slate-100 rounded-lg text-sm bg-slate-50 text-slate-400" />
          </div>
          <button type="submit" disabled={updateMut.isPending}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium px-4 py-2 rounded-lg transition">
            {updateMut.isPending ? "Saving..." : "Save Changes"}
          </button>
        </form>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <h2 className="text-sm font-semibold text-slate-800 mb-4">Change Password</h2>
        <form onSubmit={handlePw((d) => pwMut.mutate(d))} className="space-y-3">
          {["current_password", "new_password", "confirm_password"].map((field) => (
            <div key={field}>
              <label className="block text-xs font-medium text-slate-600 mb-1 capitalize">
                {field.replace(/_/g, " ")}
              </label>
              <input
                {...regPw(field, {
                  required: "Required",
                  ...(field === "confirm_password" ? { validate: (v: string) => v === watch("new_password") || "Passwords don't match" } : {}),
                  ...(field === "new_password" ? { minLength: { value: 12, message: "Min 12 characters" } } : {}),
                })}
                type="password"
                className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          ))}
          <button type="submit" disabled={pwMut.isPending}
            className="bg-slate-800 hover:bg-slate-900 disabled:bg-slate-400 text-white text-sm font-medium px-4 py-2 rounded-lg transition">
            {pwMut.isPending ? "Updating..." : "Update Password"}
          </button>
        </form>
      </div>
    </div>
  );
}
