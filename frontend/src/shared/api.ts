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

export interface NamedBlob {
  blob: Blob;
  filename: string | null;
}

const baseUrl = import.meta.env.VITE_API_URL ?? "/api/v1";

export function apiUrl(path: string): string {
  return `${baseUrl}${path}`;
}

function isFormData(value: unknown): value is FormData {
  return typeof FormData !== "undefined" && value instanceof FormData;
}

function requestHeaders(init?: RequestInit): Headers {
  const headers = new Headers(init?.headers);
  if (!isFormData(init?.body) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
}

async function apiError(response: Response): Promise<ApiError> {
  const payload = (await response.json().catch(() => ({}))) as ApiErrorShape;
  return new ApiError(
    payload.error?.message ?? "No se pudo completar la operación.",
    response.status,
    payload.error?.code,
  );
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: requestHeaders(init),
  });
  if (!response.ok) throw await apiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function filenameFromDisposition(disposition: string | null): string | null {
  if (!disposition) return null;
  const encoded = /(?:^|;)\s*filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
  if (encoded) {
    try {
      return decodeURIComponent(encoded);
    } catch {
      return encoded;
    }
  }
  const plain = /(?:^|;)\s*filename=(?:"([^"]+)"|([^;]+))/i.exec(disposition);
  return plain?.[1] ?? plain?.[2]?.trim() ?? null;
}

export async function requestBlobWithName(path: string, init: RequestInit = {}): Promise<NamedBlob> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: requestHeaders(init),
  });
  if (!response.ok) throw await apiError(response);
  return {
    blob: await response.blob(),
    filename: filenameFromDisposition(response.headers.get("Content-Disposition")),
  };
}

async function requestBlob(path: string, init: RequestInit): Promise<Blob> {
  return (await requestBlobWithName(path, init)).blob;
}

function jsonBody(value: unknown): string | FormData {
  return isFormData(value) ? value : JSON.stringify(value ?? {});
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: jsonBody(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (path: string) => request<void>(path, { method: "DELETE" }),
  raw: (path: string) => fetch(apiUrl(path)),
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
