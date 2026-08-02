import type { ApuCopyRequest, ApuDetail, ApuExportRequest } from "./types";

export interface ApiErrorShape {
  error?: { code: string; message: string; field?: string | null; correlation_id?: string };
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code = "REQUEST_FAILED",
  ) {
    super(message);
  }
}

const baseUrl = import.meta.env.VITE_API_URL ?? "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as ApiErrorShape;
    throw new ApiError(
      payload.error?.message ?? "No se pudo completar la operación.",
      response.status,
      payload.error?.code,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function requestBlob(path: string, init: RequestInit): Promise<Blob> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as ApiErrorShape;
    throw new ApiError(
      payload.error?.message ?? "No se pudo completar la operación.",
      response.status,
      payload.error?.code,
    );
  }
  return response.blob();
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (path: string) => request<void>(path, { method: "DELETE" }),
  raw: (path: string) => fetch(`${baseUrl}${path}`),
};

export function copyApusToProject(
  request: ApuCopyRequest,
): Promise<ApuDetail[]> {
  return api.post<ApuDetail[]>("/apus/copy-to-project", request);
}

export function exportSelectedApus(
  request: ApuExportRequest,
): Promise<Blob> {
  return requestBlob("/apus/export.xlsx", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
