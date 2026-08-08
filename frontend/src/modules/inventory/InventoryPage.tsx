import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { PageHeader } from "../../shared/components/PageHeader";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import type { Canton, InventoryBalance, InventoryDocument, Project, Resource, Warehouse } from "../../shared/types";
import { BalanceTable } from "./BalanceTable";
import { MovementForm } from "./MovementForm";
import { WarehousePanel } from "./WarehousePanel";

type View = "balances" | "movements" | "warehouses";
type Scope = "all" | "project" | "warehouse";
type Action = "receipt" | "transfer" | "consumption" | "return";

function balancePath(projectId: string, warehouseId: string) { const query = new URLSearchParams(); if (projectId) query.set("project_id", projectId); if (warehouseId) query.set("warehouse_id", warehouseId); return `/inventory/balances${query.size ? `?${query}` : ""}`; }
const documentLabels: Record<string, string> = { receipt: "Entrada", transfer: "Traslado", consumption: "Consumo", return: "Devolución", adjustment_in: "Ajuste de entrada", adjustment_out: "Ajuste de salida", reversal: "Reversión" };

export function InventoryPage() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>("balances");
  const [scope, setScope] = useState<Scope>("all");
  const [projectId, setProjectId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [action, setAction] = useState<Action | null>(null);
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const warehouses = useQuery({ queryKey: ["warehouses"], queryFn: () => api.get<Warehouse[]>("/warehouses") });
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api.get<Resource[]>("/resources") });
  const documents = useQuery({ queryKey: ["inventory-documents"], queryFn: () => api.get<InventoryDocument[]>("/inventory/documents") });
  const cantons = useQuery({ queryKey: ["cantons", "Azuay"], queryFn: () => api.get<Canton[]>("/locations/cantons?province=Azuay") });
  const balances = useQuery({ queryKey: ["inventory-balances", projectId, warehouseId], queryFn: () => api.get<InventoryBalance[]>(balancePath(projectId, warehouseId)) });
  const post = useMutation({ mutationFn: (documentId: string) => api.post<InventoryDocument>(`/inventory/documents/${documentId}/post`), onSuccess: async () => { await Promise.all([queryClient.invalidateQueries({ queryKey: ["inventory-documents"] }), queryClient.invalidateQueries({ queryKey: ["inventory-balances"] })]); } });
  const warehouseOptions = projectId ? warehouses.data?.filter((warehouse) => warehouse.project_ids.includes(projectId)) : warehouses.data;
  const scopedWarehouses = scope === "all" ? warehouses.data : scope === "project" ? warehouses.data?.filter((warehouse) => warehouse.project_ids.includes(projectId)) : warehouses.data?.filter((warehouse) => warehouse.id === warehouseId);
  const scopedDocuments = scope === "all" ? documents.data : scope === "project" ? documents.data?.filter((document) => document.project_id === projectId) : documents.data?.filter((document) => document.movements.some((movement) => movement.warehouse_id === warehouseId));

  function selectScope(next: Scope) { setScope(next); if (next === "all") { setProjectId(""); setWarehouseId(""); } if (next === "project") { setProjectId(projects.data?.[0]?.id ?? ""); setWarehouseId(""); } if (next === "warehouse") { setProjectId(""); setWarehouseId(warehouses.data?.[0]?.id ?? ""); } }
  function changeProject(nextProjectId: string) { setProjectId(nextProjectId); setWarehouseId(""); setScope(nextProjectId ? "project" : "all"); }
  function changeWarehouse(nextWarehouseId: string) { setWarehouseId(nextWarehouseId); setScope(nextWarehouseId ? "warehouse" : projectId ? "project" : "all"); }

  return <section className="page-stack inventory-page">
    <PageHeader index="06" title="Almacén" description="Qué hay, dónde está y qué debe volver." actions={<button className="button primary" onClick={() => { setView("movements"); setAction("receipt"); }}>Registrar entrada</button>} />
    <div className="scope-deck"><div className="scope-rail" role="group" aria-label="Alcance de inventario"><button className={scope === "all" ? "active" : ""} aria-pressed={scope === "all"} onClick={() => selectScope("all")}>Todo</button><button className={scope === "project" ? "active" : ""} aria-pressed={scope === "project"} onClick={() => selectScope("project")}>Una obra</button><button className={scope === "warehouse" ? "active" : ""} aria-pressed={scope === "warehouse"} onClick={() => selectScope("warehouse")}>Una bodega</button></div><div className="scope-filters"><label>Obra<select value={projectId} onChange={(event) => changeProject(event.target.value)}><option value="">Todas las obras</option>{projects.data?.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label>Bodega<select value={warehouseId} onChange={(event) => changeWarehouse(event.target.value)}><option value="">Todas las bodegas</option>{warehouseOptions?.map((warehouse) => <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>)}</select></label></div></div>
    <div className="inventory-tabs" role="tablist" aria-label="Vistas de almacén"><button role="tab" aria-selected={view === "balances"} onClick={() => setView("balances")}>Existencias <strong>{balances.data?.length ?? 0}</strong></button><button role="tab" aria-selected={view === "movements"} onClick={() => setView("movements")}>Movimientos <strong>{scopedDocuments?.length ?? 0}</strong></button><button role="tab" aria-selected={view === "warehouses"} onClick={() => setView("warehouses")}>Bodegas <strong>{scopedWarehouses?.length ?? 0}</strong></button></div>
    {view === "balances" ? <div className="table-panel"><div className="table-title"><div><span>Saldo publicado</span><h2>Existencias disponibles</h2></div><strong>{balances.data?.length ?? 0}</strong></div><Feedback error={balances.error} /><BalanceTable balances={balances.data} isLoading={balances.isLoading} /></div> : null}
    {view === "movements" ? <div className="inventory-section"><div className="section-toolbar"><div><span className="eyebrow">Kardex operativo</span><h2>Movimientos</h2></div><div className="inventory-actions"><button className="button primary" onClick={() => setAction("receipt")}>Registrar entrada</button><button className="button ghost" onClick={() => setAction("transfer")}>Enviar a obra</button><button className="button ghost" onClick={() => setAction("consumption")}>Registrar consumo</button><button className="button ghost" onClick={() => setAction("return")}>Registrar devolución</button></div></div>{action ? <MovementForm action={action} resources={resources.data ?? []} warehouses={warehouses.data ?? []} projects={projects.data ?? []} initialProjectId={projectId} onClose={() => setAction(null)} /> : null}<div className="table-panel"><Feedback error={documents.error} />{documents.isLoading ? <LoadingBlock /> : scopedDocuments?.length ? <div className="table-scroll"><table><thead><tr><th>Movimiento</th><th>Fecha</th><th>Responsable</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{scopedDocuments.map((document) => <tr key={document.id}><td><strong>{documentLabels[document.document_type]}</strong><small>{document.reference || "Sin referencia"}</small></td><td>{document.occurred_on}</td><td>{document.responsible}</td><td><span className={`inventory-status ${document.status}`}>{document.status === "draft" ? "Borrador" : document.status === "posted" ? "Publicado" : "Revertido"}</span></td><td>{document.status === "draft" ? <button className="text-button" onClick={() => post.mutate(document.id)} disabled={post.isPending}>Publicar</button> : "—"}</td></tr>)}</tbody></table></div> : <div className="empty-rows">No hay movimientos para este alcance. Registra una entrada o cambia el alcance.</div>}</div></div> : null}
    {view === "warehouses" ? <WarehousePanel warehouses={scopedWarehouses} projects={projects.data ?? []} cantons={cantons.data} isLoading={warehouses.isLoading} /> : null}
  </section>;
}
