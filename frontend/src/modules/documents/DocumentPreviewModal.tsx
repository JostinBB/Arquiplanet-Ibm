import { useEffect, useState } from "react";

import type { DocumentPreviewKind } from "../../shared/types";
import { AccessibleDialog } from "./AccessibleDialog";
import { previewProjectDocumentRevision } from "./documentApi";

export interface DocumentPreviewTarget {
  documentId: string;
  revisionId: string;
  title: string;
  kind: DocumentPreviewKind;
}

export function DocumentPreviewModal({
  projectId,
  target,
  onClose,
}: {
  projectId: string;
  target: DocumentPreviewTarget;
  onClose: () => void;
}) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [textPreview, setTextPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    let nextUrl: string | null = null;
    void previewProjectDocumentRevision(projectId, target.documentId, target.revisionId)
      .then(async ({ blob }) => {
        if (!active) return;
        if (target.kind === "text") {
          const content = await blob.text();
          if (active) setTextPreview(content);
          return;
        }
        nextUrl = URL.createObjectURL(blob);
        setObjectUrl(nextUrl);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "No se pudo abrir la vista previa.");
      });
    return () => {
      active = false;
      if (nextUrl) URL.revokeObjectURL(nextUrl);
    };
  }, [onClose, projectId, target.documentId, target.kind, target.revisionId]);

  return (
    <AccessibleDialog
      labelledBy="document-preview-title"
      onClose={onClose}
      className="documents-preview"
      backdropClassName="documents-preview-backdrop"
    >
        <header>
          <div><p className="eyebrow">Vista protegida</p><h2 id="document-preview-title">Vista previa de {target.title}</h2></div>
          <button className="button ghost" type="button" onClick={onClose} aria-label="Cerrar vista previa">Cerrar</button>
        </header>
        <div className="documents-preview-body">
          {error ? <p role="alert">{error}</p> : null}
          {!error && !objectUrl && textPreview === null ? <p role="status">Preparando vista previa&hellip;</p> : null}
          {target.kind === "pdf" && objectUrl ? <iframe src={objectUrl} title={`Vista previa de ${target.title}`} /> : null}
          {target.kind === "image" && objectUrl ? <img src={objectUrl} alt={`Vista previa de ${target.title}`} /> : null}
          {target.kind === "text" && textPreview !== null ? <pre>{textPreview}</pre> : null}
        </div>
    </AccessibleDialog>
  );
}
