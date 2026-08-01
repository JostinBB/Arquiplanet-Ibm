import { useQuery } from "@tanstack/react-query";
import { api } from "../../shared/api";
import type { AuditEvent } from "../../shared/types";
import { EmptyRows, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";

export function AuditPage() {
  const events = useQuery({ queryKey: ["audit"], queryFn: () => api.get<AuditEvent[]>("/audit?limit=200") });
  return <section className="page-stack"><PageHeader index="06" title="Historial" description="Registro de solo anexado: quién cambió qué, cuándo y con qué correlación." /><div className="table-panel"><div className="table-title"><div><span>Audit log</span><h2>Movimientos recientes</h2></div><strong>{events.data?.length ?? 0} eventos</strong></div>{events.isLoading ? <LoadingBlock /> : events.data?.length ? <div className="table-scroll"><table><thead><tr><th>Fecha</th><th>Actor</th><th>Entidad</th><th>Acción</th><th>Motivo</th><th>Correlación</th></tr></thead><tbody>{events.data.map((event) => <tr key={event.id}><td>{new Date(event.created_at).toLocaleString("es-EC")}</td><td className="code-cell">{event.actor}</td><td>{event.entity_type}<small>{event.entity_id}</small></td><td><span className="audit-action">{event.action}</span></td><td>{event.reason ?? "—"}</td><td className="code-cell">{event.correlation_id}</td></tr>)}</tbody></table></div> : <EmptyRows>Aún no hay eventos registrados.</EmptyRows>}</div></section>;
}
