import type { UploadProgress } from "../../shared/types";

export type UploadQueueStatus = "uploading" | "success" | "error" | "canceled";

export interface UploadQueueItem {
  id: string;
  file: File;
  categoryId: string;
  folderId: string | null;
  status: UploadQueueStatus;
  progress: UploadProgress;
  error: string | null;
  controller: AbortController;
}

function sizeLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toLocaleString("es-EC", { maximumFractionDigits: 1 })} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("es-EC", { maximumFractionDigits: 1 })} MB`;
}

function statusLabel(item: UploadQueueItem): string {
  if (item.status === "success") return "Carga completa";
  if (item.status === "error") return "Carga con error";
  if (item.status === "canceled") return "Carga cancelada";
  return item.progress.percent === null ? "Subiendo…" : `${item.progress.percent}%`;
}

export function UploadQueue({
  items,
  onCancel,
  onRetry,
}: {
  items: UploadQueueItem[];
  onCancel: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  if (!items.length) return null;
  return (
    <aside className="documents-upload-queue" aria-label="Cola de cargas" aria-live="polite">
      <header>
        <div><span>Cargas</span><strong>{items.length} en la cola</strong></div>
      </header>
      <ul>
        {items.map((item) => (
          <li className={`documents-upload-item is-${item.status}`} key={item.id}>
            <div className="documents-upload-copy">
              <strong title={item.file.name}>{item.file.name}</strong>
              <small>{sizeLabel(item.file.size)} · {statusLabel(item)}</small>
            </div>
            {item.status === "uploading" ? (
              <button type="button" onClick={() => onCancel(item.id)} aria-label={`Cancelar carga de ${item.file.name}`}>
                Cancelar
              </button>
            ) : null}
            {item.status === "error" || item.status === "canceled" ? (
              <button type="button" onClick={() => onRetry(item.id)} aria-label={`Reintentar carga de ${item.file.name}`}>
                Reintentar
              </button>
            ) : null}
            <div
              className="documents-upload-track"
              role="progressbar"
              aria-label={`Progreso de ${item.file.name}`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={item.progress.percent ?? undefined}
            >
              <span style={{ width: `${item.progress.percent ?? 12}%` }} />
            </div>
            {item.error ? <p role="alert">{item.error}</p> : null}
          </li>
        ))}
      </ul>
    </aside>
  );
}
