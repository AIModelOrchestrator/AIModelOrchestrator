"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type AuthConfig } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, inputClass, Notice } from "@/components/ui";

type PageMode = "login" | "register" | "forgot" | "verify";

export default function LoginPage() {
  const { user, login, register } = useAuth();
  const router = useRouter();

  const [mode, setMode] = useState<PageMode>("login");
  const [open, setOpen] = useState(true);
  const [recovery, setRecovery] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otp, setOtp] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    api<AuthConfig>("/auth/config")
      .then((config) => {
        setOpen(config.registration_open);
        setRecovery(Boolean(config.password_recovery));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (user) router.replace("/");
  }, [user, router]);

  function clearMessages() {
    setError(null);
    setSuccess(null);
  }

  function changeMode(nextMode: PageMode) {
    setMode(nextMode);
    clearMessages();
    setPassword("");
    setConfirmPassword("");
    setOtp("");
    setShowPassword(false);
    setShowConfirmPassword(false);
  }

  function normalizedEmail() {
    return email.trim().toLowerCase();
  }

  async function requestOtp() {
    const cleanEmail = normalizedEmail();

    await api<{ message: string }>("/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ email: cleanEmail }),
    });

    setEmail(cleanEmail);
    setMode("verify");
    setOtp("");
    setPassword("");
    setConfirmPassword("");
    setSuccess(
      "If an account exists for this email, a verification code has been sent."
    );
    setError(null);
  }

  async function confirmReset() {
    const cleanEmail = normalizedEmail();

    if (!/^\d{6}$/.test(otp)) {
      setError("Enter the 6-digit verification code.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    if (password.length < 10) {
      setError("Your new password must contain at least 10 characters.");
      return;
    }

    await api<{ message: string }>("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({
        email: cleanEmail,
        otp,
        new_password: password,
      }),
    });

    setEmail(cleanEmail);
    setPassword("");
    setConfirmPassword("");
    setOtp("");
    setMode("login");
    setSuccess(
      "Password reset successful. Please sign in with your new password."
    );
    setError(null);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();

    setBusy(true);
    clearMessages();

    try {
      const cleanEmail = normalizedEmail();

      if (!cleanEmail) {
        setError("Please enter your email address.");
        return;
      }

      if (mode === "login") {
        await login(cleanEmail, password);
      } else if (mode === "register") {
        if (password.length < 10) {
          setError("Password must contain at least 10 characters.");
          return;
        }

        if (password !== confirmPassword) {
          setError("Passwords do not match.");
          return;
        }

        await register(cleanEmail, password);
        setEmail(cleanEmail);
      } else if (mode === "forgot") {
        await requestOtp();
      } else if (mode === "verify") {
        await confirmReset();
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const registering = mode === "register";
  const forgot = mode === "forgot";
  const verifying = mode === "verify";

  const heading = registering
    ? "Create your account"
    : forgot
      ? "Forgot your password?"
      : verifying
        ? "Reset your password"
        : "Welcome back";

  const description = registering
    ? "Create an account to keep your chats, settings and API keys private."
    : forgot
      ? "Enter your registered email address. We'll send you a verification code."
      : verifying
        ? `Enter the verification code sent to ${email} and choose a new password.`
        : "Sign in to continue to AI Model Orchestrator.";

  return (
    <main className="flex min-h-dvh items-center justify-center bg-[#171719] px-4 py-10 text-[#E5E5E5]">

      <div className="w-full max-w-[420px]">

        {/* Brand */}
        <div className="mb-7 flex items-center justify-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#45454A] bg-[#252527] text-sm font-semibold text-white">
            AI
          </div>
          <span className="text-lg font-semibold tracking-tight text-[#F2F2F2]">
            AI Orchestrator
          </span>
        </div>

        {/* Authentication card */}
        <div className="rounded-xl border border-[#303034] bg-[#1E1E20] p-6 shadow-xl sm:p-8">

          <div className="mb-7">
            <h1 className="text-2xl font-semibold tracking-tight text-[#F2F2F2]">
              {heading}
            </h1>

            <p className="mt-2 text-sm leading-6 text-[#A1A1AA]">
              {description}
            </p>
          </div>

          <form onSubmit={submit} className="space-y-5">

            {/* Email */}
            {!verifying && (
              <label className="block text-sm">
                <span className="mb-2 block font-medium text-[#E5E5E5]">
                  Email address
                </span>

                <input
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={`${inputClass} w-full !border-[#38383D] !bg-[#171719] !text-[#E5E5E5] placeholder:!text-[#777780] focus:!border-[#777780] focus:!ring-0`}
                />
              </label>
            )}

            {/* OTP */}
            {verifying && (
              <label className="block text-sm">
                <span className="mb-2 block font-medium text-[#E5E5E5]">
                  Verification code
                </span>

                <input
                  type="text"
                  required
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  pattern="[0-9]{6}"
                  placeholder="Enter 6-digit OTP"
                  value={otp}
                  onChange={(e) =>
                    setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  className={`${inputClass} w-full !border-[#38383D] !bg-[#171719] !text-[#E5E5E5] placeholder:!text-[#777780] focus:!border-[#777780] focus:!ring-0`}
                />

                <span className="mt-2 block text-xs text-[#92929B]">
                  The code expires in 10 minutes.
                </span>
              </label>
            )}

            {/* Password */}
            {!forgot && (
              <label className="block text-sm">
                <span className="mb-2 block font-medium text-[#E5E5E5]">
                  {verifying ? "New password" : "Password"}
                </span>

                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={registering || verifying ? 10 : 1}
                    maxLength={200}
                    autoComplete={
                      verifying || registering
                        ? "new-password"
                        : "current-password"
                    }
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className={`${inputClass} w-full !border-[#38383D] !bg-[#171719] !pr-16 !text-[#E5E5E5] placeholder:!text-[#777780] focus:!border-[#777780] focus:!ring-0`}
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-[#92929B] transition-colors hover:text-white"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>

                {(registering || verifying) && (
                  <span className="mt-2 block text-xs text-[#92929B]">
                    At least 10 characters.
                  </span>
                )}
              </label>
            )}

            {/* Confirm password */}
            {(registering || verifying) && (
              <label className="block text-sm">
                <span className="mb-2 block font-medium text-[#E5E5E5]">
                  {registering ? "Confirm password" : "Confirm new password"}
                </span>

                <div className="relative">
                  <input
                    type={showConfirmPassword ? "text" : "password"}
                    required
                    minLength={10}
                    maxLength={200}
                    autoComplete="new-password"
                    placeholder="Re-enter your password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className={`${inputClass} w-full !border-[#38383D] !bg-[#171719] !pr-16 !text-[#E5E5E5] placeholder:!text-[#777780] focus:!border-[#777780] focus:!ring-0`}
                  />

                  <button
                    type="button"
                    onClick={() =>
                      setShowConfirmPassword(!showConfirmPassword)
                    }
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-[#92929B] transition-colors hover:text-white"
                  >
                    {showConfirmPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </label>
            )}

            {/* Messages */}
            {error && <Notice tone="err">{error}</Notice>}
            {success && <Notice tone="ok">{success}</Notice>}

            {/* Submit */}
            <Button
              type="submit"
              variant="primary"
              disabled={busy}
              className="w-full"
            >
              {busy
                ? "Please wait..."
                : registering
                  ? "Create account"
                  : forgot
                    ? "Send verification code"
                    : verifying
                      ? "Reset password"
                      : "Sign in"}
            </Button>

          </form>

          {/* Forgot password */}
          {mode === "login" && recovery && (
            <div className="mt-4 text-right">
              <button
                type="button"
                onClick={() => changeMode("forgot")}
                className="text-sm text-[#A1A1AA] transition-colors hover:text-white"
              >
                Forgot password?
              </button>
            </div>
          )}

          {/* Resend OTP */}
          {verifying && (
            <div className="mt-4 text-center">
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  clearMessages();

                  try {
                    await requestOtp();
                  } catch (err) {
                    setError((err as Error).message);
                  } finally {
                    setBusy(false);
                  }
                }}
                className="text-sm text-[#A1A1AA] transition-colors hover:text-white disabled:opacity-50"
              >
                Resend verification code
              </button>
            </div>
          )}

          {/* Bottom navigation */}
          <div className="mt-6 border-t border-[#303034] pt-5 text-center text-sm text-[#92929B]">

            {registering ? (
              <>
                Already have an account?{" "}
                <button
                  type="button"
                  className="font-medium text-[#E5E5E5] transition-colors hover:text-white"
                  onClick={() => changeMode("login")}
                >
                  Sign in
                </button>
              </>
            ) : forgot || verifying ? (
              <>
                Remembered your password?{" "}
                <button
                  type="button"
                  className="font-medium text-[#E5E5E5] transition-colors hover:text-white"
                  onClick={() => changeMode("login")}
                >
                  Back to sign in
                </button>
              </>
            ) : open ? (
              <>
                New here?{" "}
                <button
                  type="button"
                  className="font-medium text-[#E5E5E5] transition-colors hover:text-white"
                  onClick={() => changeMode("register")}
                >
                  Create an account
                </button>
              </>
            ) : (
              "New accounts are turned off on this server."
            )}

          </div>
        </div>

        {/* Footer */}
        <p className="mt-6 text-center text-xs text-[#777780]">
          AI Orchestrator · Multi-model AI workspace
        </p>

      </div>
    </main>
  );
}
