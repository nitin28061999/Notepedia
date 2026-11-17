
"use client";

import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  deleteDocument,
  fetchDocuments,
  uploadDocument,
  type DocumentResponse,
  type DocumentStatus,
} from "@/lib/api/client";

import { createSupabaseBrowserClient } from "@/lib/supabase/client";

type DocumentLibraryProps = {
  workspaceId: string;
  role: string;
  onCountChange: (count: number) => void;
};

const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"];

const STATUS_STYLES: Record<DocumentStatus, string> = {
  uploaded: "bg-blue-500/10 text-blue-300",
  processing: "bg-amber-500/10 text-amber-300",
  ready: "bg-emerald-500/10 text-emerald-300",
  failed: "bg-red-500/10 text-red-300",
};

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(date: string): string {
  return new Date(date).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export default function DocumentLibrary({
  workspaceId,
  role,
  onCountChange,
}: DocumentLibraryProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const canUpload = ["owner", "admin", "editor"].includes(
    role.toLowerCase(),
  );

  useEffect(() => {
    let active = true;

    const initialize = async () => {
      try {
        const supabase = createSupabaseBrowserClient();

        const {
          data,
          error: sessionError,
        } = await supabase.auth.getSession();

        if (sessionError) {
          throw sessionError;
        }

        if (!data.session) {
          throw new Error(
            "Your session has expired. Please sign in again.",
          );
        }

        if (!active) {
          return;
        }

        const token = data.session.access_token;

        setAccessToken(token);

        const result = await fetchDocuments(workspaceId, token);

        if (!active) {
          return;
        }

        setDocuments(result);
        onCountChange(result.length);
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to initialize document library.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };

    void initialize();

    return () => {
      active = false;
    };
  }, [workspaceId, onCountChange]);

  // Upload a document.
  async function handleUpload(file: File) {
    const extension = file.name
      .slice(file.name.lastIndexOf("."))
      .toLowerCase();

    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError(
        "Unsupported file type. Upload PDF, DOCX, TXT or MD.",
      );
      return;
    }

    if (!accessToken) {
      setError(
        "Your session is unavailable. Please sign in again.",
      );
      return;
    }

    setUploading(true);
    setError("");
    setSuccess("");

    try {
      await uploadDocument(workspaceId, file, accessToken);

      setSuccess(`${file.name} uploaded successfully.`);

      const result = await fetchDocuments(workspaceId, accessToken);
      setDocuments(result);
      onCountChange(result.length);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Document upload failed.",
      );
    } finally {
      setUploading(false);

      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  // Delete a document.
  async function handleDelete(document: DocumentResponse) {
    if (!accessToken) {
      setError(
        "Your session is unavailable. Please sign in again.",
      );
      return;
    }

    const confirmed = window.confirm(
      `Are you sure you want to delete "${document.original_filename}"?`,
    );

    if (!confirmed) {
      return;
    }

    setDeletingId(document.id);
    setError("");
    setSuccess("");

    try {
      await deleteDocument(
        workspaceId,
        document.id,
        accessToken,
      );

      const result = await fetchDocuments(workspaceId, accessToken);
      setDocuments(result);
      onCountChange(result.length);

      setSuccess(
        `${document.original_filename} deleted successfully.`,
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to delete this document.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="mt-10">
      {/* Header and actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold">
            Document Library
          </h2>

          <p className="mt-1 text-sm text-slate-400">
            Manage the documents in your knowledge workspace.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => {
              if (accessToken) {
                setLoading(true);
                setError("");

                void fetchDocuments(workspaceId, accessToken)
                  .then((result) => {
                    setDocuments(result);
                    onCountChange(result.length);
                  })
                  .catch((err: unknown) => {
                    setError(
                      err instanceof Error
                        ? err.message
                        : "Unable to refresh documents.",
                    );
                  })
                  .finally(() => setLoading(false));
              }
            }}
            disabled={loading || !accessToken}
            className="rounded-lg border border-white/10 px-4 py-2 text-sm text-slate-300 transition hover:bg-white/10 disabled:opacity-50"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>

          {canUpload && (
            <>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                className="hidden"
                disabled={uploading}
                onChange={(event) => {
                  const file = event.target.files?.[0];

                  if (file) {
                    void handleUpload(file);
                  }
                }}
              />

              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={uploading}
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-500 disabled:opacity-50"
              >
                {uploading
                  ? "Uploading..."
                  : "+ Upload document"}
              </button>
            </>
          )}
        </div>
      </div>

      {/* Notifications */}
      <div className="mt-5 space-y-3">
        {error && (
          <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-300">
            {error}
          </div>
        )}

        {success && (
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-4 text-sm text-emerald-300">
            {success}
          </div>
        )}
      </div>

      {/* Document list */}
      <div className="mt-6 overflow-hidden rounded-2xl border border-white/10 bg-slate-900/70">
        <div className="flex items-center justify-between border-b border-white/10 px-6 py-4">
          <h3 className="text-sm font-medium">
            All documents
          </h3>

          <span className="text-xs text-slate-400">
            {documents.length}{" "}
            {documents.length === 1 ? "document" : "documents"}
          </span>
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-400">
            Loading your documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-500/10 text-2xl">
              📄
            </div>

            <h3 className="mt-4 font-medium">
              No documents yet
            </h3>

            <p className="mx-auto mt-2 max-w-sm text-sm text-slate-400">
              Upload your first document to start building your AI
              knowledge base.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/10">
            {documents.map((document) => (
              <div
                key={document.id}
                className="flex flex-wrap items-center justify-between gap-4 px-6 py-5 transition hover:bg-white/[0.02]"
              >
                <div className="flex min-w-0 flex-1 items-center gap-4">
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/5 text-xl">
                    📄
                  </div>

                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      {document.original_filename}
                    </p>

                    <p className="mt-1 text-xs text-slate-500">
                      {formatFileSize(document.size_bytes)}
                      {" · "}
                      {formatDate(document.created_at)}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-medium capitalize ${
                      STATUS_STYLES[document.processing_status]
                    }`}
                  >
                    {document.processing_status}
                  </span>

                  <button
                    type="button"
                    onClick={() => void handleDelete(document)}
                    disabled={deletingId === document.id}
                    className="rounded-lg border border-red-500/20 px-3 py-2 text-xs text-red-300 transition hover:bg-red-500/10 disabled:opacity-50"
                  >
                    {deletingId === document.id
                      ? "Deleting..."
                      : "Delete"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="mt-3 text-xs text-slate-500">
        Supported formats: PDF, DOCX, TXT and Markdown.
      </p>
    </section>
  );
}
