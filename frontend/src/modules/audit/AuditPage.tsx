import { useQuery } from "@tanstack/react-query";

import { api } from "../../shared/api";
import type { AuditEvent } from "../../shared/types";
import { EmptyRows, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";

const entities: Record<string, string> = {
  project: "Proyecto", resource: "Recurso", resource_price: "Precio",
  apu: "APU", apu_version: "Versión de APU", apu_component: "Componente",
  budget: "Presupuesto", budget_section: "Rubro", budget_item: "Partida",
};
const actions: Record<string, string> = {
  create: "Creado", update: "Actualizado", publish: "Publicado", duplicate: "Duplicado",
  copy: "Copiado", recalculate: "Recalculado", archive: "Archivado", delete: "Eliminado", export: "Exportado",
};

export function AuditPage() {
  const events = useQuery({ queryKey: ["audit"], queryFn: () => api.get<AuditEvent[]>("/audit?limit=200") });
  return <section className="page-stack">
    <PageHeader index="08" title="Historial" description="Consulta los cambios realizados en tus proyectos y costos." />
    <div className="table-panel">
      <div className="table-title"><div><span>Actividad</span><h2>Movimientos recientes</h2></div><strong>{events.data?.length ?? 0}</strong></div>
      {events.isLoading ? <LoadingBlock /> : events.data?.length ? <div className="table-scroll"><table>
        <thead><tr><th>Fecha</th><th>Elemento</th><th>Acción</th><th>Motivo</th></tr></thead>
        <tbody>{events.data.map((event) => <tr key={event.id}>
          <td>{new Date(event.created_at).toLocaleString("es-EC")}</td>
          <td>{entities[event.entity_type] ?? "Registro"}</td>
          <td><span className="audit-action">{actions[event.action] ?? event.action}</span></td>
          <td>{event.reason ?? "Sin observaciones"}</td>
        </tr>)}</tbody>
      </table></div> : <EmptyRows>Aún no hay movimientos registrados.</EmptyRows>}
    </div>
  </section>;
}
