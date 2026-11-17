
"use client";

import { useState, type FormEvent } from "react";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

type AuthMode = "signin" | "signup";

type BackendProfile = {
  user: {
    id: string;
    email: string | null;
    display_name: string | null;
  };
  workspace: {
    id: string;
    name: string;
    role: string;
  };
};

async function syncWithBackend(accessToken: string): Promise<BackendProfile> {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL;

  if (!apiUrl) {
    throw new Error("Backend API URL is not configured.");
  }

  const response = await fetch(`${apiUrl}/auth/me`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    const message =
      errorData?.detail || "Unable to connect your account to Notepedia.";

    throw new Error(
      typeof message === "string" ? message : "Backend authentication failed.",
    );
  }

  return response.json() as Promise<BackendProfile>;
}

export default function AuthForm() {
  const [mode, setMode] = useState<AuthMode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [profile, setProfile] = useState<BackendProfile | null>(null);

  function switchMode(nextMode: AuthMode) {
    setMode(nextMode);
    setErrorMessage("");
    setSuccessMessage("");
    setProfile(null);
    setPassword("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setErrorMessage("");
    setSuccessMessage("");
    setProfile(null);
    setIsLoading(true);

    try {
      const supabase = createSupabaseBrowserClient();

      if (mode === "signup") {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
        });

        if (error) {
          throw error;
        }

        if (!data.session) {
          setSuccessMessage(
            "Your account has been created. Please check your email and confirm your address before signing in.",
          );
          return;
        }

        const backendProfile = await syncWithBackend(
          data.session.access_token,
        );

        setProfile(backendProfile);
        setSuccessMessage("Your Notepedia account is ready.");
      } else {
        const { data, error } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });

        if (error) {
          throw error;
        }

        if (!data.session) {
          throw new Error("Sign-in succeeded, but no active session was returned.");
        }

        const backendProfile = await syncWithBackend(
          data.session.access_token,
        );

        setProfile(backendProfile);
        setSuccessMessage("You have successfully signed in.");
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f7f8fc] px-5 py-12">
      <div className="grid w-full max-w-6xl overflow-hidden rounded-3xl bg-white shadow-xl shadow-slate-200/60 lg:grid-cols-2">
        <section className="relative hidden flex-col justify-between overflow-hidden bg-[#171b3b] p-12 text-white lg:flex">
          <div className="absolute -right-28 -top-28 h-80 w-80 rounded-full bg-indigo-500/20 blur-3xl" />
          <div className="absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-blue-500/20 blur-3xl" />

          <div className="relative z-10">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-white text-xl font-bold text-indigo-700">
                N
              </div>
              <span className="text-2xl font-bold tracking-tight">
                Notepedia
              </span>
            </div>

            <div className="mt-28 max-w-md">
              <p className="mb-5 text-sm font-semibold uppercase tracking-[0.2em] text-indigo-300">
                Your knowledge, connected
              </p>
              <h1 className="text-4xl font-bold leading-tight">
                Turn your documents into answers.
              </h1>
              <p className="mt-6 text-lg leading-8 text-slate-300">
                One secure workspace for your documents, knowledge, and
                AI-powered conversations.
              </p>
            </div>
          </div>

          <div className="relative z-10 rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur-sm">
            <p className="text-sm leading-6 text-slate-300">
              Upload your documents, ask questions in natural language, and
              get answers grounded in your own information.
            </p>
            <p className="mt-4 text-xs font-medium text-indigo-300">
              YOUR PERSONAL AI KNOWLEDGE WORKSPACE
            </p>
          </div>
        </section>

        <section className="flex items-center justify-center px-6 py-12 sm:px-12 lg:px-14">
          <div className="w-full max-w-md">
            <div className="mb-10 lg:hidden">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-700 text-lg font-bold text-white">
                  N
                </div>
                <span className="text-2xl font-bold text-slate-900">
                  Notepedia
                </span>
              </div>
            </div>

            <div>
              <p className="text-sm font-semibold text-indigo-600">
                WELCOME TO NOTEPEDIA
              </p>
              <h2 className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
                {mode === "signin" ? "Welcome back" : "Create your account"}
              </h2>
              <p className="mt-2 text-sm leading-6 text-slate-500">
                {mode === "signin"
                  ? "Sign in to continue to your knowledge workspace."
                  : "Create an account to start building your knowledge workspace."}
              </p>
            </div>

            <div className="mt-8 grid grid-cols-2 rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => switchMode("signin")}
                className={`rounded-lg py-2.5 text-sm font-semibold transition ${
                  mode === "signin"
                    ? "bg-white text-indigo-700 shadow-sm"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                Sign in
              </button>

              <button
                type="button"
                onClick={() => switchMode("signup")}
                className={`rounded-lg py-2.5 text-sm font-semibold transition ${
                  mode === "signup"
                    ? "bg-white text-indigo-700 shadow-sm"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                Sign up
              </button>
            </div>

            <form onSubmit={handleSubmit} className="mt-7 space-y-5">
              <div>
                <label
                  htmlFor="email"
                  className="mb-2 block text-sm font-semibold text-slate-700"
                >
                  Email address
                </label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
                />
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="mb-2 block text-sm font-semibold text-slate-700"
                >
                  Password
                </label>

                <div className="relative">
                  <input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={
                      mode === "signin" ? "current-password" : "new-password"
                    }
                    required
                    minLength={6}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="Enter your password"
                    className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 pr-20 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword((current) => !current)}
                    className="absolute inset-y-0 right-3 text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>

                <p className="mt-2 text-xs text-slate-400">
                  Password must contain at least 6 characters.
                </p>
              </div>

              {errorMessage && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
                >
                  {errorMessage}
                </div>
              )}

              {successMessage && (
                <div
                  role="status"
                  className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
                >
                  <p>{successMessage}</p>

                  {profile && (
                    <div className="mt-3 border-t border-emerald-200 pt-3">
                      <p>
                        Workspace: <strong>{profile.workspace.name}</strong>
                      </p>
                      <p className="mt-1">
                        Role: <strong>{profile.workspace.role}</strong>
                      </p>
                      <p className="mt-2 text-xs">
                        Account: {profile.user.email}
                      </p>
                    </div>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={isLoading}
                className="flex w-full items-center justify-center rounded-xl bg-indigo-700 px-4 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-200 transition hover:bg-indigo-800 focus:outline-none focus:ring-4 focus:ring-indigo-200 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isLoading
                  ? "Please wait..."
                  : mode === "signin"
                    ? "Sign in to Notepedia"
                    : "Create account"}
              </button>
            </form>

            <p className="mt-8 text-center text-xs leading-6 text-slate-400">
              Secure authentication powered by Supabase.
              <br />
              Your workspace access is managed by Notepedia.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
