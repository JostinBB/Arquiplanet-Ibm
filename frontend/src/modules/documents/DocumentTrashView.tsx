import { useState } from "react";

import type { DocumentTrashItem, DocumentTrashPage } from "../../shared/types";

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
  canMutate,
  onRestore,
  onPurge,
}: {
  page?: DocumentTrashPage;
  isLoading: boolean;
  canMutate: boolean;
  onRestore: (item: DocumentTrashItem) => void;
  onPurge: (item: DocumentTrashItem) => void;
}) {
  const [purgeCandidate, setPurgeCandidate] = useState<DocumentTrashItem | null>(null);
  if (isLoading) return <div className="documents-trash-state" role="status">{"Leyendo papelera\u2026"}</div>;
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
                  <button className="button ghost" type="button" onClick={() => onRestore(item)} aria-label={`Restaurar ${identity.name}`}>Restaurar</button>
                  <button
                    className="text-button danger"
                    type="button"
                    disabled={!canPurge}
                    onClick={() => setPurgeCandidate(item)}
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
      {purgeCandidate ? (
        <div className="documents-dialog-backdrop" role="presentation">
          <section className="documents-dialog" role="dialog" aria-modal="true" aria-labelledby="purge-document-title">
            <header><p className="eyebrow">Acci&oacute;n irreversible</p><h2 id="purge-document-title">Eliminar {trashIdentity(purgeCandidate).name} definitivamente</h2></header>
            <p>Se borrar&aacute; el archivo y todo su historial. Esta acci&oacute;n no se puede deshacer.</p>
            <footer>
              <button className="button ghost" type="button" onClick={() => setPurgeCandidate(null)}>Cancelar</button>
              <button className="button danger" type="button" onClick={() => { onPurge(purgeCandidate); setPurgeCandidate(null); }}>Confirmar eliminaci&oacute;n definitiva</button>
            </footer>
          </section>
        </div>
      ) : null}
    </section>
  );
}
