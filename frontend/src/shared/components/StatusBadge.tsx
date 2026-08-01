const labels: Record<string, string> = { draft: "Borrador", published: "Publicado", active: "Activo", archived: "Archivado" };

export function StatusBadge({ status }: { status: string }) {
  return <span className={`status-badge status-${status}`}>{labels[status] ?? status}</span>;
}
