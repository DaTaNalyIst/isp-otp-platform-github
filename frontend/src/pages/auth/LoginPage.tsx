/**
 * Login Page — Step 1: credentials → OTP channel selection.
 */
import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import toast from "react-hot-toast";
import { ShieldCheckIcon, EyeIcon, EyeSlashIcon } from "@heroicons/react/24/outline";
import { useAuthStore } from "../../store/authStore";

interface LoginForm {
  identifier: string;
  password: string;
  channel: "sms" | "email";
}

export default function LoginPage() {
  const navigate = useNavigate();
  const { initiateLogin, isLoading } = useAuthStore();
  const [showPassword, setShowPassword] = useState(false);

  const {
    register, handleSubmit, formState: { errors },
  } = useForm<LoginForm>({ defaultValues: { channel: "sms" } });

  const onSubmit = async (data: LoginForm) => {
    try {
      const response = await initiateLogin(data.identifier, data.password, data.channel);
      toast.success(`OTP sent to ${response.destination}`);
      navigate("/login/verify", { state: { otpRequestId: response.otp_request_id, destination: response.destination } });
    } catch (err: any) {
      const code = err?.response?.data?.error?.code;
      const message = err?.response?.data?.error?.message || "Login failed. Please try again.";

      if (code === "USER_LOCKED_OUT") {
        toast.error("Account locked. Please contact support.");
      } else if (code === "RATE_LIMIT_EXCEEDED") {
        toast.error("Too many attempts. Please wait before retrying.");
      } else {
        toast.error(message);
      }
    }
  };

  return (
    <div className="w-full max-w-md">
      {/* Logo */}
      <div className="text-center mb-8">
        <div className="inline-flex items-center justify-center w-14 h-14 bg-blue-600 rounded-2xl mb-4 shadow-lg">
          <ShieldCheckIcon className="w-8 h-8 text-white" />
        </div>
        <h1 className="text-2xl font-bold text-slate-900">Welcome back</h1>
        <p className="text-slate-500 text-sm mt-1">Sign in to ISP OTP Platform</p>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-8">
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          {/* Identifier */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Email or Phone Number
            </label>
            <input
              {...register("identifier", { required: "Email or phone is required" })}
              type="text"
              placeholder="user@example.com or +254712345678"
              className="w-full px-4 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
              autoComplete="username"
            />
            {errors.identifier && (
              <p className="text-red-500 text-xs mt-1">{errors.identifier.message}</p>
            )}
          </div>

          {/* Password */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Password</label>
            <div className="relative">
              <input
                {...register("password", { required: "Password is required" })}
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                className="w-full px-4 py-2.5 pr-10 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
                autoComplete="current-password"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                {showPassword ? <EyeSlashIcon className="w-4 h-4" /> : <EyeIcon className="w-4 h-4" />}
              </button>
            </div>
            {errors.password && (
              <p className="text-red-500 text-xs mt-1">{errors.password.message}</p>
            )}
          </div>

          {/* OTP Channel */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">
              Send OTP via
            </label>
            <div className="grid grid-cols-2 gap-3">
              {[
                { value: "sms", label: "📱 SMS" },
                { value: "email", label: "✉️ Email" },
              ].map(({ value, label }) => (
                <label key={value} className="cursor-pointer">
                  <input
                    {...register("channel")}
                    type="radio"
                    value={value}
                    className="peer sr-only"
                  />
                  <div className="px-4 py-2.5 border border-slate-200 rounded-lg text-sm text-center font-medium text-slate-600 peer-checked:border-blue-500 peer-checked:bg-blue-50 peer-checked:text-blue-700 hover:border-slate-300 transition">
                    {label}
                  </div>
                </label>
              ))}
            </div>
          </div>

          {/* Submit */}
          <button
            type="submit"
            disabled={isLoading}
            className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-semibold py-2.5 px-4 rounded-lg text-sm transition flex items-center justify-center gap-2"
          >
            {isLoading ? (
              <>
                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                Sending OTP...
              </>
            ) : "Continue"}
          </button>
        </form>

        <p className="text-center text-sm text-slate-500 mt-6">
          Don't have an account?{" "}
          <Link to="/register" className="text-blue-600 hover:text-blue-700 font-medium">
            Register
          </Link>
        </p>
      </div>

      <p className="text-center text-xs text-slate-400 mt-6">
        Protected by 2-Factor Authentication
      </p>
    </div>
  );
}
