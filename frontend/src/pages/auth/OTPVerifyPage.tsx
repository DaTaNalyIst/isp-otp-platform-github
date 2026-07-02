/**
 * OTP Verify Page — Step 2: enter OTP with countdown timer + resend.
 */
import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import toast from "react-hot-toast";
import { ShieldCheckIcon, ArrowLeftIcon } from "@heroicons/react/24/outline";
import { useAuthStore } from "../../store/authStore";
import { otpAPI } from "../../services/api";

const OTP_LENGTH = 6;
const RESEND_COOLDOWN = 60;

export default function OTPVerifyPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as { otpRequestId: string; destination: string } | null;
  const { completeLogin, isLoading, pendingOtpRequestId } = useAuthStore();

  const [otp, setOtp] = useState<string[]>(Array(OTP_LENGTH).fill(""));
  const [countdown, setCountdown] = useState(RESEND_COOLDOWN);
  const [canResend, setCanResend] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const inputRefs = useRef<HTMLInputElement[]>([]);

  const otpRequestId = state?.otpRequestId || pendingOtpRequestId || "";
  const destination = state?.destination || "";

  // Countdown timer
  useEffect(() => {
    if (countdown <= 0) { setCanResend(true); return; }
    const t = setTimeout(() => setCountdown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [countdown]);

  // Auto-submit when all digits entered
  useEffect(() => {
    const code = otp.join("");
    if (code.length === OTP_LENGTH && !code.includes("")) {
      handleVerify(code);
    }
  }, [otp]);

  if (!otpRequestId) {
    navigate("/login");
    return null;
  }

  const handleInput = (index: number, value: string) => {
    if (!/^[0-9A-Za-z]?$/.test(value)) return;
    const next = [...otp];
    next[index] = value.toUpperCase();
    setOtp(next);
    if (value && index < OTP_LENGTH - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handleKeyDown = (index: number, e: React.KeyboardEvent) => {
    if (e.key === "Backspace" && !otp[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    }
    if (e.key === "ArrowLeft" && index > 0) inputRefs.current[index - 1]?.focus();
    if (e.key === "ArrowRight" && index < OTP_LENGTH - 1) inputRefs.current[index + 1]?.focus();
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData("text").replace(/\s/g, "").toUpperCase().slice(0, OTP_LENGTH);
    const next = [...otp];
    pasted.split("").forEach((c, i) => { next[i] = c; });
    setOtp(next);
    inputRefs.current[Math.min(pasted.length, OTP_LENGTH - 1)]?.focus();
  };

  const handleVerify = async (code: string) => {
    setIsVerifying(true);
    try {
      await completeLogin(code);
      toast.success("Verified! Welcome back.");
      navigate("/");
    } catch (err: any) {
      const errorCode = err?.response?.data?.error?.code;
      const message = err?.response?.data?.error?.message || "Verification failed.";

      if (errorCode === "OTP_EXPIRED") {
        toast.error("OTP has expired. Please request a new one.");
      } else if (errorCode === "OTP_MAX_ATTEMPTS") {
        toast.error("Too many attempts. Please start over.");
        navigate("/login");
      } else {
        toast.error(message);
      }
      // Clear OTP fields on error
      setOtp(Array(OTP_LENGTH).fill(""));
      inputRefs.current[0]?.focus();
    } finally {
      setIsVerifying(false);
    }
  };

  const handleResend = async () => {
    if (!canResend) return;
    try {
      await otpAPI.resend(otpRequestId);
      toast.success("OTP resent!");
      setCountdown(RESEND_COOLDOWN);
      setCanResend(false);
      setOtp(Array(OTP_LENGTH).fill(""));
      inputRefs.current[0]?.focus();
    } catch (err: any) {
      toast.error(err?.response?.data?.error?.message || "Failed to resend OTP.");
    }
  };

  const otpCode = otp.join("");
  const isComplete = otpCode.length === OTP_LENGTH && !otp.includes("");

  return (
    <div className="w-full max-w-md">
      <div className="text-center mb-8">
        <div className="inline-flex items-center justify-center w-14 h-14 bg-blue-600 rounded-2xl mb-4 shadow-lg">
          <ShieldCheckIcon className="w-8 h-8 text-white" />
        </div>
        <h1 className="text-2xl font-bold text-slate-900">Enter your OTP</h1>
        <p className="text-slate-500 text-sm mt-1">
          Code sent to <span className="font-medium text-slate-700">{destination}</span>
        </p>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-8">
        {/* OTP Input Grid */}
        <div className="flex gap-2 justify-center mb-6" onPaste={handlePaste}>
          {otp.map((digit, i) => (
            <input
              key={i}
              ref={(el) => { if (el) inputRefs.current[i] = el; }}
              type="text"
              inputMode="numeric"
              maxLength={1}
              value={digit}
              onChange={(e) => handleInput(i, e.target.value)}
              onKeyDown={(e) => handleKeyDown(i, e)}
              className={`w-11 h-14 text-center text-xl font-bold border-2 rounded-xl focus:outline-none transition ${
                digit
                  ? "border-blue-500 bg-blue-50 text-blue-700"
                  : "border-slate-200 text-slate-900 focus:border-blue-500"
              }`}
              autoFocus={i === 0}
            />
          ))}
        </div>

        {/* Verify button (manual — also auto-submits) */}
        <button
          onClick={() => handleVerify(otpCode)}
          disabled={!isComplete || isVerifying || isLoading}
          className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-slate-200 disabled:text-slate-400 text-white font-semibold py-2.5 px-4 rounded-lg text-sm transition flex items-center justify-center gap-2 mb-4"
        >
          {isVerifying ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              Verifying...
            </>
          ) : "Verify OTP"}
        </button>

        {/* Resend */}
        <div className="text-center">
          {canResend ? (
            <button
              onClick={handleResend}
              className="text-blue-600 hover:text-blue-700 text-sm font-medium"
            >
              Resend OTP
            </button>
          ) : (
            <p className="text-slate-400 text-sm">
              Resend available in{" "}
              <span className="font-semibold text-slate-600 tabular-nums">{countdown}s</span>
            </p>
          )}
        </div>

        {/* Back */}
        <button
          onClick={() => navigate("/login")}
          className="flex items-center gap-1 text-slate-400 hover:text-slate-600 text-sm mt-6 mx-auto"
        >
          <ArrowLeftIcon className="w-4 h-4" />
          Back to login
        </button>
      </div>

      <p className="text-center text-xs text-slate-400 mt-6">
        Never share your OTP with anyone
      </p>
    </div>
  );
}
