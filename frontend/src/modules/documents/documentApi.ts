import {
  ApiError,
  type ApiErrorShape,
  api,
  apiUrl,
  requestBlobWithName,
  type NamedBlob,
} from "../../shared/api";
import type {
  DocumentArchiveSelection,
  DocumentBulkMove,
  DocumentBulkSelection,
  DocumentCategory,
  DocumentItemPage,
  DocumentMutationResult,
  DocumentRevision,
  DocumentTrashPage,
  DocumentUploadResult,
  ProjectDocument,
  ProjectFolder,
  UploadProgress,
} from "../../shared/types";

export interface DocumentItemQuery {
  categoryId: string;
  folderId?: string | null;
  query?: string;
  type?: "all" | "folder" | "document";
  sort?: "name_asc" | "name_desc" | "updated_desc";
  includeDeleted?: boolean;
  limit?: number;
  offset?: number;
}

export interface ProjectDocumentUploadInput {
  projectId: string;
  categoryId: string;
  file: File;
  folderId?: string | null;
  title?: string;
  note?: string;
  onProgress?: (progress: UploadProgress) => void;
  signal?: AbortSignal;
}

export interface ProjectDocumentRevisionUploadInput {
  projectId: string;
  documentId: string;
  file: File;
  note?: string;
  onProgress?: (progress: UploadProgress) => void;
  signal?: AbortSignal;
}

export type ProjectDocumentUploadOutcome = DocumentUploadResult | { canceled: true };

export interface ProjectDocumentUpdateInput {
  name?: string;
  description?: string | null;
  folder_id?: string | null;
  category_id?: string | null;
  tag_names?: string[];
  row_version: number;
}

function queryString(values: Record<string, string | number | boolean | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
}

function parseXhrPayload(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return {};
  }
}

function uploadWithXhr(
  path: string,
  form: FormData,
  signal: AbortSignal | undefined,
  onProgress: ((progress: UploadProgress) => void) | undefined,
): Promise<ProjectDocumentUploadOutcome> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let settled = false;
    const finish = (result: ProjectDocumentUploadOutcome) => {
      if (settled) return;
      settled = true;
      signal?.removeEventListener("abort", abortRequest);
      resolve(result);
    };
    const fail = (error: ApiError) => {
      if (settled) return;
      settled = true;
      signal?.removeEventListener("abort", abortRequest);
      reject(error);
    };
    const abortRequest = () => xhr.abort();

    xhr.open("POST", apiUrl(path));
    xhr.upload.onprogress = (event) => {
      const total = event.lengthComputable ? event.total : null;
      const percent = total && total > 0
        ? Math.min(100, Math.max(0, Math.round((event.loaded / total) * 100)))
        : null;
      onProgress?.({ loaded: event.loaded, total, percent });
    };
    xhr.onload = () => {
      const payload = parseXhrPayload(xhr.responseText);
      if (xhr.status >= 200 && xhr.status < 300) {
        finish(payload as DocumentUploadResult);
        return;
      }
      const envelope = payload as ApiErrorShape;
      fail(new ApiError(
        envelope.error?.message ?? "No se pudo completar la operación.",
        xhr.status,
        envelope.error?.code,
      ));
    };
    xhr.onerror = () => fail(new ApiError("No se pudo conectar con el servidor.", xhr.status, "NETWORK_ERROR"));
    xhr.onabort = () => finish({ canceled: true });
    signal?.addEventListener("abort", abortRequest, { once: true });
    xhr.send(form);
    if (signal?.aborted) abortRequest();
  });
}

export function getProjectDocumentCategories(projectId: string): Promise<DocumentCategory[]> {
  return api.get(`/projects/${projectId}/documents/categories`);
}

export function getProjectDocumentFolders(
  projectId: string,
  categoryId: string,
  parentId?: string | null,
  includeDeleted = false,
): Promise<ProjectFolder[]> {
  return api.get(`/projects/${projectId}/documents/folders${queryString({
    category_id: categoryId, parent_id: parentId, include_deleted: includeDeleted,
  })}`);
}

export function getProjectDocumentItems(
  projectId: string,
  input: DocumentItemQuery,
): Promise<DocumentItemPage> {
  return api.get(`/projects/${projectId}/documents/items${queryString({
    category_id: input.categoryId,
    folder_id: input.folderId,
    q: input.query,
    type: input.type,
    sort: input.sort,
    include_deleted: input.includeDeleted,
    limit: input.limit,
    offset: input.offset,
  })}`);
}

export function createProjectDocumentFolder(
  projectId: string,
  input: { category_id: string; parent_id?: string | null; name: string },
): Promise<ProjectFolder> {
  return api.post(`/projects/${projectId}/documents/folders`, input);
}

export function updateProjectDocumentFolder(
  projectId: string,
  folderId: string,
  input: { name?: string; parent_id?: string | null; row_version: number },
): Promise<ProjectFolder> {
  return api.patch(`/projects/${projectId}/documents/folders/${folderId}`, input);
}

export function getProjectDocument(projectId: string, documentId: string): Promise<ProjectDocument> {
  return api.get(`/projects/${projectId}/documents/documents/${documentId}`);
}

export function getProjectDocumentRevisions(projectId: string, documentId: string): Promise<DocumentRevision[]> {
  return api.get(`/projects/${projectId}/documents/documents/${documentId}/revisions`);
}

export function updateProjectDocument(
  projectId: string,
  documentId: string,
  input: ProjectDocumentUpdateInput,
): Promise<ProjectDocument> {
  return api.patch(`/projects/${projectId}/documents/documents/${documentId}`, input);
}

export function uploadProjectDocument(input: ProjectDocumentUploadInput): Promise<ProjectDocumentUploadOutcome> {
  const form = new FormData();
  form.set("file", input.file);
  form.set("category_id", input.categoryId);
  if (input.folderId) form.set("folder_id", input.folderId);
  if (input.title) form.set("title", input.title);
  if (input.note) form.set("note", input.note);
  return uploadWithXhr(`/projects/${input.projectId}/documents/upload`, form, input.signal, input.onProgress);
}

export function uploadProjectDocumentRevision(
  input: ProjectDocumentRevisionUploadInput,
): Promise<ProjectDocumentUploadOutcome> {
  const form = new FormData();
  form.set("file", input.file);
  if (input.note) form.set("note", input.note);
  return uploadWithXhr(
    `/projects/${input.projectId}/documents/documents/${input.documentId}/revisions`,
    form,
    input.signal,
    input.onProgress,
  );
}

export function downloadProjectDocument(projectId: string, documentId: string): Promise<NamedBlob> {
  return requestBlobWithName(`/projects/${projectId}/documents/documents/${documentId}/download`);
}

export function downloadProjectDocumentRevision(
  projectId: string,
  documentId: string,
  revisionId: string,
): Promise<NamedBlob> {
  return requestBlobWithName(`/projects/${projectId}/documents/documents/${documentId}/revisions/${revisionId}/download`);
}

export function previewProjectDocumentRevision(
  projectId: string,
  documentId: string,
  revisionId: string,
): Promise<NamedBlob> {
  return requestBlobWithName(`/projects/${projectId}/documents/documents/${documentId}/revisions/${revisionId}/preview`);
}

export function downloadProjectDocumentSelection(
  projectId: string,
  selection: DocumentArchiveSelection,
): Promise<NamedBlob> {
  return requestBlobWithName(`/projects/${projectId}/documents/download.zip`, {
    method: "POST",
    body: JSON.stringify(selection),
  });
}

export function downloadAllProjectDocuments(projectId: string, includeHistory = false): Promise<NamedBlob> {
  return requestBlobWithName(
    `/projects/${projectId}/documents/download-all.zip${queryString({ include_history: includeHistory })}`,
  );
}

export function bulkMoveProjectDocuments(
  projectId: string,
  input: DocumentBulkMove,
): Promise<DocumentMutationResult> {
  return api.post(`/projects/${projectId}/documents/bulk/move`, input);
}

export function trashProjectDocuments(
  projectId: string,
  selection: DocumentBulkSelection,
): Promise<DocumentMutationResult> {
  return api.post(`/projects/${projectId}/documents/trash`, selection);
}

export function restoreProjectDocuments(
  projectId: string,
  selection: DocumentBulkSelection,
): Promise<DocumentMutationResult> {
  return api.post(`/projects/${projectId}/documents/restore`, selection);
}

export function getProjectDocumentTrash(
  projectId: string,
  pagination: { limit?: number; offset?: number } = {},
): Promise<DocumentTrashPage> {
  return api.get(`/projects/${projectId}/documents/trash${queryString(pagination)}`);
}

export function purgeProjectDocumentTrashItem(
  projectId: string,
  kind: "folder" | "document",
  itemId: string,
): Promise<void> {
  return api.delete(`/projects/${projectId}/documents/trash/${kind}/${itemId}`);
}
