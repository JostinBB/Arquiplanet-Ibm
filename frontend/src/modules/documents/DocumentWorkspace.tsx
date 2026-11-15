import { useRef, useState, type DragEvent } from "react";

import type { DocumentItem, ProjectFolder } from "../../shared/types";
import { DocumentsEmptyState } from "./DocumentsEmptyState";

export type DocumentView = "list" | "grid";

export function DocumentWorkspace({
  items,
  isLoading,
  hasMore,
  isLoadingMore,
  canUpload,
  view,
  selectedItemId,
  selectedIds,
  folderTrail,
  onUpload,
  onCreateFolder,
  onFiles,
  onOpenFolder,
  onNavigateBreadcrumb,
  onSelectItem,
  onTogglePage,
  onToggleSelection,
  onViewChange,
  onLoadMore,
}: {
  items: DocumentItem[];
  isLoading: boolean;
  hasMore?: boolean;
  isLoadingMore?: boolean;
  canUpload: boolean;
  view: DocumentView;
  selectedItemId: string | null;
  selectedIds: Set<string>;
  folderTrail: ProjectFolder[];
  onUpload: () => void;
  onCreateFolder: () => void;
  onFiles: (files: File[]) => void;
  onOpenFolder: (item: DocumentItem) => void;
  onNavigateBreadcrumb: (index: number) => void;
  onSelectItem: (item: DocumentItem) => void;
  onTogglePage: () => void;
  onToggleSelection: (item: DocumentItem, index: number, extendRange: boolean) => void;
  onViewChange: (view: DocumentView) => void;
  onLoadMore?: () => void;
}) {
  const [isDragging, setIsDragging] = useState(false);
  const shiftPressedRef = useRef(false);
  const handleDrag = (event: DragEvent<HTMLElement>) => {
    if (!canUpload) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setIsDragging(true);
  };
  const handleDrop = (event: DragEvent<HTMLElement>) => {
    if (!canUpload) return;
    event.preventDefault();
    setIsDragging(false);
    const files = Array.from(event.dataTransfer.files);
    if (files.length) onFiles(files);
  };

  if (isLoading) {
    return <div className="documents-workspace documents-skeleton" role="status">Leyendo archivos de la obra…</div>;
  }
  return (
    <main
      className={`documents-workspace ${isDragging ? "is-dragging" : ""}`}
      id="documents-workspace"
      aria-label="Zona de carga"
      onDragEnter={handleDrag}
      onDragOver={handleDrag}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
    >
      {isDragging ? <div className="documents-drop-overlay" role="status">Suelta los archivos para cargarlos</div> : null}
      <nav className="documents-breadcrumbs" aria-label="Ruta de carpetas">
        <button type="button" onClick={() => onNavigateBreadcrumb(-1)} aria-label="Volver a raíz">Raíz</button>
        {folderTrail.map((folder, index) => (
          <span key={folder.id}>
            <span aria-hidden="true">/</span>
            <button type="button" onClick={() => onNavigateBreadcrumb(index)} aria-current={index === folderTrail.length - 1 ? "page" : undefined}>
              {folder.name}
            </button>
          </span>
        ))}
      </nav>
      <header className="documents-workspace-toolbar">
        <div>
          <span>Raíz de la selección</span>
          <strong>{items.length} {items.length === 1 ? "elemento" : "elementos"}</strong>
        </div>
        <div className="documents-view-switch" aria-label="Presentación de archivos">
          <button type="button" aria-label="Vista de lista" aria-pressed={view === "list"} onClick={() => onViewChange("list")}>Lista</button>
          <button type="button" aria-label="Vista de cuadrícula" aria-pressed={view === "grid"} onClick={() => onViewChange("grid")}>Cuadrícula</button>
        </div>
      </header>
      {items.length ? (
        <>
          <label className="documents-select-page">
            <input
              type="checkbox"
              aria-label="Seleccionar página"
              checked={items.every((item) => selectedIds.has(item.folder?.id ?? item.document?.id ?? ""))}
              onChange={onTogglePage}
            />
            <span>Seleccionar página</span>
          </label>
          <div className={`documents-items is-${view}`} aria-label="Archivos y carpetas">
          {items.map((item, index) => {
            const folder = item.folder;
            const document = item.document;
            const id = folder?.id ?? document?.id ?? "";
            const name = folder?.name ?? document?.title ?? "Elemento sin nombre";
            const meta = folder
              ? "Carpeta"
              : `${document?.current_revision.safe_extension.toUpperCase() || "ARCHIVO"} · ${document?.current_revision.size_bytes.toLocaleString("es-EC") ?? 0} B`;
            return (
              <article
                className={`documents-item ${selectedItemId === id ? "is-selected" : ""}`}
                key={`${item.kind}-${id}`}
              >
                <input
                  className="documents-item-check"
                  type="checkbox"
                  aria-label={`Seleccionar ${name}`}
                  checked={selectedIds.has(id)}
                  onMouseDown={(event) => {
                    shiftPressedRef.current = event.shiftKey;
                  }}
                  onChange={(event) => {
                    const nativeEvent = event.nativeEvent as MouseEvent;
                    const extendRange = nativeEvent.shiftKey || shiftPressedRef.current;
                    shiftPressedRef.current = false;
                    onToggleSelection(item, index, extendRange);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Shift" && !shiftPressedRef.current) {
                      shiftPressedRef.current = true;
                      onToggleSelection(item, index, true);
                    }
                  }}
                  onKeyUp={(event) => {
                    if (event.key === "Shift") shiftPressedRef.current = false;
                  }}
                />
                <button
                  className="documents-item-open"
                  type="button"
                  aria-label={`Abrir detalles de ${name}`}
                  aria-pressed={selectedItemId === id}
                  title={folder ? `Doble clic o Enter para abrir ${name}` : name}
                  onClick={() => onSelectItem(item)}
                  onDoubleClick={() => folder && onOpenFolder(item)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && folder) {
                      event.preventDefault();
                      onOpenFolder(item);
                    }
                  }}
                >
                  <span className="documents-item-mark" aria-hidden="true">{folder ? "□" : document?.current_revision.safe_extension.slice(0, 4).toUpperCase()}</span>
                  <span className="documents-item-copy"><strong title={name}>{name}</strong><small>{meta}</small></span>
                  <span className="documents-item-status">{folder ? "Abrir" : `R${document?.current_revision.revision_number ?? 1}`}</span>
                </button>
              </article>
            );
          })}
          </div>
          {hasMore ? (
            <button
              className="button ghost documents-load-more"
              type="button"
              onClick={onLoadMore}
              disabled={isLoadingMore}
            >
              {isLoadingMore ? "Leyendo\u2026" : "Cargar mas documentos"}
            </button>
          ) : null}
        </>
      ) : (
        <DocumentsEmptyState onUpload={onUpload} onCreateFolder={onCreateFolder} readOnly={!canUpload} />
      )}
    </main>
  );
}
