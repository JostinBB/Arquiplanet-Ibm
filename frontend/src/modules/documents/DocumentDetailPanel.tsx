import { useEffect, useRef, useState } from "react";

import type {
  DocumentCategory,
  DocumentItem,
  DocumentRevision,
  ProjectDocument,
} from "../../shared/types";

function sizeLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toLocaleString("es-EC", { maximumFractionDigits: 1 })} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("es-EC", { maximumFractionDigits: 1 })} MB`;
}

export interface DocumentEditInput {
  name: string;
  description: string;
  category_id: string;
  tag_names: string[];
  row_version: number;
}

export function DocumentDetailPanel({
  item,
  documentDetail,
  revisions,
  categories,
  canEdit,
  isDocumentLoading,
  documentLoadError,
  isHistoryLoading,
  historyLoadError,
  isSaving,
  isUploadingRevision,
  error,
  onSave,
  onDownload,
  onDownloadRevision,
  onPreview,
  onPreviewRevision,
  onUploadRevision,
  onOpenFolder,
}: {
  item: DocumentItem | null;
  documentDetail?: ProjectDocument | null;
  revisions?: DocumentRevision[];
  categories?: DocumentCategory[];
  canEdit?: boolean;
  isDocumentLoading?: boolean;
  documentLoadError?: unknown;
  isHistoryLoading?: boolean;
  historyLoadError?: unknown;
  isSaving?: boolean;
  isUploadingRevision?: boolean;
  error?: string | null;
  onSave?: (input: DocumentEditInput) => void;
  onDownload: (item: DocumentItem) => void;
  onDownloadRevision?: (revision: DocumentRevision) => void;
  onPreview: (item: DocumentItem) => void;
  onPreviewRevision?: (revision: DocumentRevision) => void;
  onUploadRevision?: (file: File) => void;
  onOpenFolder: (item: DocumentItem) => void;
}) {
  const document = documentDetail ?? item?.document ?? null;
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [tags, setTags] = useState("");
  const initializedDocumentId = useRef<string | null>(null);

  useEffect(() => {
    if (!document) {
      initializedDocumentId.current = null;
      return;
    }
    if (initializedDocumentId.current === document.id) return;
    initializedDocumentId.current = document.id;
    setName(document.title);
    setDescription(document.description ?? "");
    setCategoryId(document.category_id);
    setTags(document.tags.map((tag) => tag.name).join(", "));
  }, [document]);

  if (!item) {
    return (
      <aside className="documents-detail" aria-label="Detalles del elemento">
        <div className="documents-detail-empty">
          <span aria-hidden="true">⌁</span>
          <strong>Sin selecci&oacute;n</strong>
          <p>Elige un archivo o carpeta para consultar sus datos.</p>
        </div>
      </aside>
    );
  }

  if (item.folder) {
    return (
      <aside className="documents-detail" aria-label="Detalles del elemento">
        <header><span>Carpeta</span><h2 title={item.folder.name}>{item.folder.name}</h2></header>
        <dl>
          <div><dt>Ubicaci&oacute;n</dt><dd>{item.folder.parent_id ? "Carpeta anidada" : "Ra\u00edz de categor\u00eda"}</dd></div>
          <div><dt>Versi&oacute;n de datos</dt><dd>{item.folder.row_version}</dd></div>
        </dl>
        <button className="button primary" type="button" onClick={() => onOpenFolder(item)}>Abrir carpeta</button>
      </aside>
    );
  }

  if (!document) return null;
  const revision = document.current_revision;
  const history = revisions?.length ? revisions : [revision];
  return (
    <aside className="documents-detail" aria-label="Detalles del elemento">
      <header>
        <span>{revision.safe_extension.toUpperCase() || "Archivo"}</span>
        <h2 title={document.title}>{document.title}</h2>
        <p>{document.category.name}</p>
      </header>
      {isDocumentLoading ? <p className="documents-detail-state" role="status">Leyendo detalle del documento…</p> : null}
      {documentLoadError ? (
        <p className="documents-inline-error" role="alert">
          {documentLoadError instanceof Error ? documentLoadError.message : "No se pudo cargar el detalle del documento."}
        </p>
      ) : null}
      <dl>
        <div><dt>Tama&ntilde;o</dt><dd>{sizeLabel(revision.size_bytes)}</dd></div>
        <div><dt>Revisi&oacute;n vigente</dt><dd>R{revision.revision_number} de {document.revision_count}</dd></div>
        <div><dt>Formato</dt><dd>{revision.media_type || "Archivo t\u00e9cnico"}</dd></div>
        <div><dt>Huella</dt><dd title={revision.sha256}>{revision.sha256.slice(0, 12)}&hellip;</dd></div>
      </dl>
      {canEdit && onSave ? (
        <form
          className="documents-detail-form"
          onSubmit={(event) => {
            event.preventDefault();
            onSave({
              name: name.trim(),
              description: description.trim(),
              category_id: categoryId,
              tag_names: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
              row_version: document.row_version,
            });
          }}
        >
          <label className="field"><span>Nombre</span><input value={name} onChange={(event) => setName(event.currentTarget.value)} /></label>
          <label className="field"><span>Descripci&oacute;n</span><textarea value={description} onChange={(event) => setDescription(event.currentTarget.value)} /></label>
          <label className="field">
            <span>Categor&iacute;a</span>
            <select value={categoryId} onChange={(event) => setCategoryId(event.currentTarget.value)}>
              {(categories ?? [document.category]).map((category) => (
                <option key={category.id} value={category.id}>{category.name}</option>
              ))}
            </select>
          </label>
          <label className="field"><span>Etiquetas</span><input value={tags} placeholder="aprobado, entrega" onChange={(event) => setTags(event.currentTarget.value)} /></label>
          {error ? <p className="documents-inline-error" role="alert">{error}</p> : null}
          <button className="button primary" type="submit" disabled={!name.trim() || isSaving || isDocumentLoading || Boolean(documentLoadError)}>
            {isSaving ? "Guardando\u2026" : "Guardar cambios"}
          </button>
        </form>
      ) : document.description ? <p className="documents-detail-description">{document.description}</p> : null}
      <div className="documents-detail-actions">
        {revision.preview_kind ? (
          <button className="button ghost" type="button" onClick={() => onPreview(item)} aria-label={`Vista previa de ${document.title}`}>
            Vista previa
          </button>
        ) : null}
        <button className="button primary" type="button" onClick={() => onDownload(item)} aria-label={`Descargar ${document.title}`}>
          Descargar
        </button>
      </div>
      <section className="documents-history" aria-labelledby={`history-${document.id}`}>
        <header>
          <h3 id={`history-${document.id}`}>Historial de revisiones</h3>
          {canEdit && onUploadRevision ? (
            <label className="button ghost documents-revision-upload">
              <span>{isUploadingRevision ? "Subiendo\u2026" : "Nueva revisi\u00f3n"}</span>
              <input
                type="file"
                aria-label={`Subir nueva revisi\u00f3n de ${document.title}`}
                disabled={isUploadingRevision}
                onChange={(event) => {
                  const file = event.currentTarget.files?.[0];
                  if (file) onUploadRevision(file);
                  event.currentTarget.value = "";
                }}
              />
            </label>
          ) : null}
        </header>
        {isHistoryLoading ? <p className="documents-detail-state" role="status">Leyendo historial…</p> : null}
        {historyLoadError ? (
          <p className="documents-inline-error" role="alert">
            {historyLoadError instanceof Error ? historyLoadError.message : "No se pudo cargar el historial."}
          </p>
        ) : null}
        {!isHistoryLoading && !historyLoadError ? <ol>
          {history.map((entry) => (
            <li key={entry.id}>
              <div><strong>R{entry.revision_number}</strong><span>{entry.note ?? entry.original_filename}</span></div>
              <div>
                {entry.preview_kind && onPreviewRevision ? (
                  <button className="text-button" type="button" onClick={() => onPreviewRevision(entry)} aria-label={`Vista previa revisi\u00f3n R${entry.revision_number}`}>Ver</button>
                ) : null}
                {onDownloadRevision ? (
                  <button className="text-button" type="button" onClick={() => onDownloadRevision(entry)} aria-label={`Descargar revisi\u00f3n R${entry.revision_number}`}>Descargar</button>
                ) : null}
              </div>
            </li>
          ))}
        </ol> : null}
      </section>
    </aside>
  );
}
