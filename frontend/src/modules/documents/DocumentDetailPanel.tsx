import type { DocumentItem } from "../../shared/types";

function sizeLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toLocaleString("es-EC", { maximumFractionDigits: 1 })} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("es-EC", { maximumFractionDigits: 1 })} MB`;
}

export function DocumentDetailPanel({
  item,
  onDownload,
  onPreview,
  onOpenFolder,
}: {
  item: DocumentItem | null;
  onDownload: (item: DocumentItem) => void;
  onPreview: (item: DocumentItem) => void;
  onOpenFolder: (item: DocumentItem) => void;
}) {
  if (!item) {
    return (
      <aside className="documents-detail" aria-label="Detalles del elemento">
        <div className="documents-detail-empty">
          <span aria-hidden="true">⌁</span>
          <strong>Sin selección</strong>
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
          <div><dt>Ubicación</dt><dd>{item.folder.parent_id ? "Carpeta anidada" : "Raíz de categoría"}</dd></div>
          <div><dt>Versión de datos</dt><dd>{item.folder.row_version}</dd></div>
        </dl>
        <button className="button primary" type="button" onClick={() => onOpenFolder(item)}>Abrir carpeta</button>
      </aside>
    );
  }

  const document = item.document;
  if (!document) return null;
  const revision = document.current_revision;
  return (
    <aside className="documents-detail" aria-label="Detalles del elemento">
      <header>
        <span>{revision.safe_extension.toUpperCase() || "Archivo"}</span>
        <h2 title={document.title}>{document.title}</h2>
        <p>{document.category.name}</p>
      </header>
      <dl>
        <div><dt>Tamaño</dt><dd>{sizeLabel(revision.size_bytes)}</dd></div>
        <div><dt>Revisión vigente</dt><dd>R{revision.revision_number} de {document.revision_count}</dd></div>
        <div><dt>Formato</dt><dd>{revision.media_type || "Archivo técnico"}</dd></div>
        <div><dt>Huella</dt><dd title={revision.sha256}>{revision.sha256.slice(0, 12)}…</dd></div>
      </dl>
      {document.description ? <p className="documents-detail-description">{document.description}</p> : null}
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
    </aside>
  );
}
