
export type AuthMeResponse = {
  user: {
    id: string;
    email: string | null;
    display_name: string | null;
    avatar_url?: string | null;
  };
  workspace: {
    id: string;
    name: string;
    description?: string | null;
    workspace_type?: string;
    role: string;
  };
};

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "ready"
  | "failed";

export type DocumentResponse = {
  id: string;
  workspace_id: string;
  uploaded_by_user_id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  processing_status: DocumentStatus;
  created_at: string;
  updated_at: string;
};

export type WorkspaceResponse = {
  id: string;
  name: string;
  description: string | null;
  workspace_type: string;
  created_at: string;
  role: string;
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

function getApiUrl(path: string): string {
  if (!API_BASE_URL) {
    throw new Error("Backend API URL is not configured.");
  }

  return `${API_BASE_URL.replace(/\/$/, "")}${path}`;
}

async function getErrorMessage(response: Response): Promise<string> {
  const payload: unknown = await response.json().catch(() => null);

  if (
    payload &&
    typeof payload === "object" &&
    "detail" in payload
  ) {
  const { detail } = payload;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) =>
          item &&
          typeof item === "object" &&
          "msg" in item &&
          typeof item.msg === "string"
            ? item.msg
            : "Invalid request.",
        )
        .join(" ");
    }
  }

  return `API request failed (${response.status}).`;
}

export async function apiRequest<T>(
  path: string,
  accessToken: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);

  headers.set("Authorization", `Bearer ${accessToken}`);

  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(getApiUrl(path), {
    ...options,
    headers,
  });

  if (!response.ok) {
    throw new Error(await getErrorMessage(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function fetchCurrentProfile(
  accessToken: string,
): Promise<AuthMeResponse> {
  return apiRequest<AuthMeResponse>("/auth/me", accessToken);
}

export function fetchDocuments(
  workspaceId: string,
  accessToken: string,
): Promise<DocumentResponse[]> {
  return apiRequest<DocumentResponse[]>(
    `/workspaces/${encodeURIComponent(workspaceId)}/documents`,
    accessToken,
  );
}

export function uploadDocument(
  workspaceId: string,
  file: File,
  accessToken: string,
): Promise<DocumentResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequest<DocumentResponse>(
    `/workspaces/${encodeURIComponent(workspaceId)}/documents`,
    accessToken,
    {
      method: "POST",
      body: formData,
    },
  );
}

export function deleteDocument(
  workspaceId: string,
  documentId: string,
  accessToken: string,
): Promise<void> {
  return apiRequest<void>(
    `/workspaces/${encodeURIComponent(workspaceId)}/documents/${encodeURIComponent(documentId)}`,
    accessToken,
    {
      method: "DELETE",
    },
  );
}
