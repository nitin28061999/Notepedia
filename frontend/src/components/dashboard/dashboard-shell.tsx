
"use client";

import { useEffect, useState, type ReactElement } from "react";
import { useRouter } from "next/navigation";

import DocumentLibrary from "@/components/documents/document-library";
import {
  fetchCurrentProfile,
  type AuthMeResponse,
} from "@/lib/api/client";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

type DashboardDocumentLibraryProps = {
  workspaceId: string;
  role: string;
  onCountChange: (count: number) => void;
};

const DocumentLibraryComponent =
  DocumentLibrary as unknown as (
    props: DashboardDocumentLibraryProps,
  ) => ReactElement;

export default function DashboardShell() {
  const router = useRouter();

  const [profile, setProfile] = useState<AuthMeResponse | null>(null);
  const [documentCount, setDocumentCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let requestVersion = 0;
    let lastAccessToken: string | null | undefined;

    async function loadProfile(accessToken: string | null) {
      const currentVersion = ++requestVersion;

      if (!accessToken) {
        if (active) {
          setProfile(null);
          setLoading(false);
          setError("");
          router.replace("/");
        }
        return;
      }

      setLoading(true);
      setError("");

      try {
        const currentProfile = await fetchCurrentProfile(accessToken);

        if (!active || currentVersion !== requestVersion) {
          return;
        }

        setProfile(currentProfile);
        setError("");
      } catch (err) {
        if (!active || currentVersion !== requestVersion) {
          return;
        }

        setProfile(null);
        setError(
          err instanceof Error
            ? err.message
            : "Unable to load your workspace.",
        );
      } finally {
        if (active && currentVersion === requestVersion) {
          setLoading(false);
        }
      }
    }

    let supabase;

    try {
      supabase = createSupabaseBrowserClient();
    } catch (err) {
      void Promise.resolve().then(() => {
        if (!active) {
          return;
        }

        setError(
          err instanceof Error
            ? err.message
            : "Unable to initialize authentication.",
        );
        setLoading(false);
      });

      return;
    }

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "INITIAL_SESSION") {
        return;
      }

      const accessToken = session?.access_token ?? null;

      if (
        event !== "SIGNED_OUT" &&
        accessToken === lastAccessToken
      ) {
        return;
      }

      lastAccessToken = accessToken;

      // Run outside the Supabase auth callback.
      void Promise.resolve().then(() => {
        if (active) {
          void loadProfile(accessToken);
        }
      });
    });

    void supabase.auth
      .getSession()
      .then(({ data, error: sessionError }) => {
        if (!active) {
          return;
        }

        if (sessionError) {
          throw sessionError;
        }

        const accessToken = data.session?.access_token ?? null;

        if (accessToken === lastAccessToken) {
          return;
        }

        lastAccessToken = accessToken;
        void loadProfile(accessToken);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }

        setError(
          err instanceof Error
            ? err.message
            : "Unable to verify your sign-in session.",
        );
        setLoading(false);
      });

    return () => {
      active = false;
      requestVersion++;
      subscription.unsubscribe();
    };
  }, [router]);

  async function handleSignOut() {
    setSigningOut(true);
    setError("");

    const supabase = createSupabaseBrowserClient();

    const { error: signOutError } =
      await supabase.auth.signOut();

    if (signOutError) {
      setError(signOutError.message);
      setSigningOut(false);
      return;
    }

    router.replace("/");
    router.refresh();
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-300">
        <div className="text-center">
          <div className="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-2 border-slate-600 border-t-blue-500" />
          <p className="text-sm">
            Loading your workspace...
          </p>
        </div>
      </main>
    );
  }

  if (error && !profile) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-6 text-slate-100">
        <div className="w-full max-w-md rounded-2xl border border-white/10 bg-slate-900 p-8">
          <h1 className="text-xl font-semibold">
            Unable to load Notepedia
          </h1>

          <p className="mt-3 text-sm text-red-300">
            {error}
          </p>

          <button
            onClick={handleSignOut}
            disabled={signingOut}
            className="mt-6 rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-900 disabled:opacity-50"
          >
            {signingOut ? "Signing out..." : "Return to sign in"}
          </button>
        </div>
      </main>
    );
  }

  if (!profile) {
    return null;
  }

  return (
    <main className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="hidden w-64 shrink-0 border-r border-white/10 bg-slate-900/70 p-6 md:flex md:flex-col">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-lg font-bold">
            N
          </div>

          <div>
            <p className="text-lg font-semibold tracking-tight">
              Notepedia
            </p>
            <p className="text-xs text-slate-400">
              Knowledge workspace
            </p>
          </div>
        </div>

        <nav className="mt-12 space-y-2">
          <div className="rounded-xl bg-blue-500/10 px-4 py-3 text-sm font-medium text-blue-300">
            Dashboard
          </div>

          <div className="rounded-xl px-4 py-3 text-sm text-slate-400">
            Document library
          </div>

          <div className="rounded-xl px-4 py-3 text-sm text-slate-400">
            AI Chat
          </div>

          <div className="rounded-xl px-4 py-3 text-sm text-slate-400">
            Settings
          </div>
        </nav>

        <div className="mt-auto rounded-xl border border-white/10 bg-white/[0.03] p-4">
          <p className="text-xs text-slate-500">
            CURRENT WORKSPACE
          </p>

          <p className="mt-2 truncate text-sm font-medium">
            {profile.workspace.name}
          </p>

          <p className="mt-1 text-xs capitalize text-slate-400">
            {profile.workspace.role}
          </p>
        </div>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 px-6 py-5 md:px-10">
          <div>
            <p className="text-sm text-slate-400">
              Workspace
            </p>

            <h1 className="mt-1 text-xl font-semibold">
              {profile.workspace.name}
            </h1>
          </div>

          <div className="flex items-center gap-4">
            <div className="hidden text-right sm:block">
              <p className="max-w-56 truncate text-sm font-medium">
                {profile.user.display_name || profile.user.email}
              </p>

              <p className="text-xs capitalize text-slate-400">
                {profile.workspace.role}
              </p>
            </div>

            <button
              onClick={handleSignOut}
              disabled={signingOut}
              className="rounded-lg border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/10 disabled:opacity-50"
            >
              {signingOut ? "Signing out..." : "Sign out"}
            </button>
          </div>
        </header>

        <div className="flex-1 px-6 py-10 md:px-10">
          <div className="mx-auto max-w-6xl">
            <div>
              <p className="text-sm font-medium text-blue-400">
                YOUR KNOWLEDGE HUB
              </p>

              <h2 className="mt-3 text-3xl font-semibold tracking-tight">
                Welcome to Notepedia
              </h2>

              <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-400">
                Your documents, knowledge, and AI-powered conversations
                live in one secure workspace.
              </p>
            </div>

            <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-2xl border border-white/10 bg-slate-900/70 p-6">
                <p className="text-sm text-slate-400">
                  Documents
                </p>

                <p className="mt-3 text-3xl font-semibold">
                  {documentCount}
                </p>

                <p className="mt-2 text-xs text-slate-500">
                  Your uploaded knowledge base
                </p>
              </div>

              <div className="rounded-2xl border border-white/10 bg-slate-900/70 p-6">
                <p className="text-sm text-slate-400">
                  Workspace role
                </p>

                <p className="mt-3 text-2xl font-semibold capitalize">
                  {profile.workspace.role}
                </p>

                <p className="mt-2 text-xs text-slate-500">
                  Your current access level
                </p>
              </div>

              <div className="rounded-2xl border border-white/10 bg-slate-900/70 p-6">
                <p className="text-sm text-slate-400">
                  AI knowledge assistant
                </p>

                <p className="mt-3 text-2xl font-semibold">
                  Ready to build
                </p>

                <p className="mt-2 text-xs text-slate-500">
                  Ask questions across your documents
                </p>
              </div>
            </div>

            <DocumentLibraryComponent
              workspaceId={profile.workspace.id}
              role={profile.workspace.role}
              onCountChange={setDocumentCount}
            />
          </div>
        </div>

        <footer className="border-t border-white/10 px-6 py-4 text-center text-xs text-slate-500">
          Notepedia · Your secure AI knowledge workspace
        </footer>
      </section>
    </main>
  );
}
