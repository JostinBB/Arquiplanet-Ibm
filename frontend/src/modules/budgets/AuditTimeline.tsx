import { useQuery } from "@tanstack/react-query";
import { api } from "../../shared/api";
import type { AuditEvent } from "../../shared/types";

const labels: Record<string, string> = { create: "Creado", update: "Actualizado", publish: "Publicado", duplicate: "Duplicado", recalculate: "Recalculado", export: "Exportado" };

export function AuditTimeline({ budgetId }: { budgetId: string }) {
  const events = useQuery({ queryKey: ["audit", "budget", budgetId], queryFn: () => api.get<AuditEvent[]>(`/audit?entity_type=budget&entity_id=${budgetId}`) });
  return <div className="audit-timeline"><h3>Trazabilidad</h3>{events.data?.map((event) => <article key={event.id}><span className="audit-node" /><div><strong>{labels[event.action] ?? event.action}</strong><small>{new Date(event.created_at).toLocaleString("es-EC")} · {event.actor}</small>{event.reason ? <p>{event.reason}</p> : null}</div></article>)}{events.data?.length === 0 ? <p className="muted-copy">Aún no hay movimientos.</p> : null}</div>;
}
