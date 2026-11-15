import { useState } from "react";

import type { DocumentTrashItem, DocumentTrashPage } from "../../shared/types";
import { AccessibleDialog } from "./AccessibleDialog";

function trashIdentity(item: DocumentTrashItem) {
  const entity = item.document ?? item.folder;
  return {
    id: entity?.id ?? "",
    name: item.document?.title ?? item.folder?.name ?? "Elemento",
    rowVersion: entity?.row_version ?? 1,
    purgeAfter: entity?.purge_after ?? null,
    deletedAt: entity?.deleted_at ?? null,
  };
}

function dateLabel(value: string | null): string {
  if (!value) return "Fecha no disponible";
  return new Intl.DateTimeFormat("es-EC", { dateStyle: "medium" }).format(new Date(value));
}

function retentionLabel(purgeAfter: string | null): string {
  if (!purgeAfter) return "La fecha de eliminaci\u00f3n definitiva no est\u00e1 disponible.";
  const remainingDays = Math.ceil((new Date(purgeAfter).getTime() - Date.now()) / 86_400_000);
  if (remainingDays <= 0) return "Retenci\u00f3n cumplida; puede eliminarse definitivamente.";
  return `Quedan ${remainingDays} ${remainingDays === 1 ? "d\u00eda" : "d\u00edas"}. Eliminaci\u00f3n disponible desde ${dateLabel(purgeAfter)}.`;
}

export function DocumentTrashView({
  page,
  isLoading,
  error,
  hasMore,
  isLoadingMore,
  canMutate,
  restorePendingId,
  onRetry,
  onLoadMore,
  onRestore,
  onPurge,
}: {
  page?: DocumentTrashPage;
  isLoading: boolean;
  error?: unknown;
  hasMore?: boolean;
  isLoadingMore?: boolean;
  canMutate: boolean;
  restorePendingId?: string | null;
  onRetry?: () => void;
  onLoadMore?: () => void;
  onRestore: (item: DocumentTrashItem) => void;
  onPurge: (item: DocumentTrashItem) => Promise<string | null>;
}) {
  const [purgeCandidate, setPurgeCandidate] = useState<DocumentTrashItem | null>(null);
  const [purgeError, setPurgeError] = useState<string | null>(null);
  const [isPurging, setIsPurging] = useState(false);
  if (isLoading) return <div className="documents-trash-state" role="status">{"Leyendo papelera\u2026"}</div>;
  if (error) {
    return (
      <div className="documents-trash-state documents-trash-error">
        <p role="alert">{error instanceof Error ? error.message : "No se pudo cargar la papelera."}</p>
        {onRetry ? <button className="button ghost" type="button" onClick={onRetry}>Reintentar papelera</button> : null}
      </div>
    );
  }
  if (!page?.items.length) {
    return (
      <div className="documents-trash-state">
        <span aria-hidden="true">{"\u2713"}</span>
        <h2>{"La papelera est\u00e1 vac\u00eda"}</h2>
        <p>{"No hay documentos pendientes de eliminaci\u00f3n."}</p>
      </div>
    );
  }
  return (
    <section className="documents-trash" aria-labelledby="documents-trash-title">
      <header><div><p className="eyebrow">Retenci&oacute;n segura</p><h2 id="documents-trash-title">Papelera documental</h2></div><strong>{page.total} {page.total === 1 ? "elemento" : "elementos"}</strong></header>
      <div className="documents-trash-list">
        {page.items.map((item) => {
          const identity = trashIdentity(item);
          const canPurge = Boolean(identity.purgeAfter && new Date(identity.purgeAfter).getTime() <= Date.now());
          return (
            <article key={`${item.kind}-${identity.id}`}>
              <div className="documents-trash-mark" aria-hidden="true">{item.kind === "folder" ? "□" : "DOC"}</div>
              <div>
                <h3>{identity.name}</h3>
                <p>Enviada a papelera el {dateLabel(identity.deletedAt)}</p>
                <small>{retentionLabel(identity.purgeAfter)}</small>
              </div>
              {canMutate ? (
                <div className="documents-trash-actions">
                  <button
                    className="button ghost"
                    type="button"
                    disabled={restorePendingId === identity.id}
                    onClick={() => onRestore(item)}
                    aria-label={`Restaurar ${identity.name}`}
                  >
                    {restorePendingId === identity.id ? "Restaurando\u2026" : "Restaurar"}
                  </button>
                  <button
                    className="text-button danger"
                    type="button"
                    disabled={!canPurge}
                    onClick={() => {
                      setPurgeError(null);
                      setPurgeCandidate(item);
                    }}
                    aria-label={`Eliminar definitivamente ${identity.name}`}
                  >
                    Eliminar definitivamente
                  </button>
                </div>
              ) : null}
            </article>
          );
        })}
      </div>
      {hasMore ? (
        <button className="button ghost documents-load-more" type="button" onClick={onLoadMore} disabled={isLoadingMore}>
          {isLoadingMore ? "Leyendo\u2026" : "Cargar mas de la papelera"}
        </button>
      ) : null}
      {purgeCandidate ? (
        <AccessibleDialog
          labelledBy="purge-document-title"
          onClose={() => {
            if (!isPurging) setPurgeCandidate(null);
          }}
        >
            <header><p className="eyebrow">Acci&oacute;n irreversible</p><h2 id="purge-document-title">Eliminar {trashIdentity(purgeCandidate).name} definitivamente</h2></header>
            <p>Se borrar&aacute; el archivo y todo su historial. Esta acci&oacute;n no se puede deshacer.</p>
            {purgeError ? <p className="documents-inline-error" role="alert">{purgeError}</p> : null}
            <footer>
              <button className="button ghost" type="button" disabled={isPurging} onClick={() => setPurgeCandidate(null)}>Cancelar</button>
              <button
                className="button danger"
                type="button"
                disabled={isPurging}
                onClick={() => {
                  setPurgeError(null);
                  setIsPurging(true);
                  void onPurge(purgeCandidate).then((message) => {
                    if (message) setPurgeError(message);
                    else setPurgeCandidate(null);
                  }).finally(() => setIsPurging(false));
                }}
              >
                {isPurging ? "Eliminando\u2026" : "Confirmar eliminación definitiva"}
              </button>
            </footer>
        </AccessibleDialog>
      ) : null}
    </section>
  );
}
