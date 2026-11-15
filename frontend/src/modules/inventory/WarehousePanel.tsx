import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import type { Canton, Project, Warehouse } from "../../shared/types";
import { Feedback, EmptyRows, LoadingBlock } from "../../shared/components/Feedback";

type Props = {
  warehouses?: Warehouse[];
  projects: Project[];
  cantons?: Canton[];
  isLoading: boolean;
  warehouseError?: unknown;
  cantonError?: unknown;
  onRetryWarehouses: () => void;
  onRetryCantons: () => void;
};

export function WarehousePanel({ warehouses, projects, cantons, isLoading, warehouseError, cantonError, onRetryWarehouses, onRetryCantons }: Props) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [confirmArchiveId, setConfirmArchiveId] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Warehouse>("/warehouses", body),
    onSuccess: async () => {
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["warehouses"] });
    },
  });
  const archive = useMutation({
    mutationFn: (warehouseId: string) => api.post<Warehouse>(`/warehouses/${warehouseId}/archive`),
    onSuccess: async () => {
      setConfirmArchiveId(null);
      await queryClient.invalidateQueries({ queryKey: ["warehouses"] });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const projectIds = form.getAll("project_ids").map(String);
    create.mutate({
      name: form.get("name"),
      canton_id: form.get("canton_id"),
      address: form.get("address") || null,
      project_ids: projectIds,
      default_project_id: form.get("default_project_id") || null,
    });
  }

  function archiveAction(warehouse: Warehouse) {
    if (archive.variables === warehouse.id && archive.error) {
      return <><Feedback error={archive.error} /><button type="button" className="text-button inventory-action-button" onClick={() => archive.mutate(warehouse.id)}>Reintentar archivo</button></>;
    }
    if (confirmArchiveId === warehouse.id) {
      return <div className="inventory-confirm-actions">
        <button type="button" className="text-button danger-text inventory-action-button" onClick={() => archive.mutate(warehouse.id)} disabled={archive.isPending}>Confirmar archivo de {warehouse.name}</button>
        <button type="button" className="text-button inventory-action-button" onClick={() => setConfirmArchiveId(null)}>Cancelar archivo de {warehouse.name}</button>
      </div>;
    }
    return <button type="button" className="text-button danger-text inventory-action-button" onClick={() => setConfirmArchiveId(warehouse.id)} disabled={archive.isPending}>Archivar {warehouse.name}</button>;
  }

  return <div className="inventory-section">
    <div className="section-toolbar"><div><span className="eyebrow">Ubicaciones físicas</span><h2>Bodegas</h2></div><button className="button primary" onClick={() => setOpen((value) => !value)}>Nueva bodega</button></div>
    {open ? <form className="editor-panel inventory-form" aria-label="Crear bodega" onSubmit={submit}>
      <div className="panel-title"><span>Ubicación estable</span><h2>Crear bodega</h2></div>
      <label>Nombre<input name="name" required placeholder="Bodega central" /></label>
      {cantonError ? <div className="inventory-query-error span-2" role="alert"><span>No se pudieron cargar los cantones. Reintenta para elegir la ubicación de la bodega.</span><button type="button" className="button ghost" onClick={onRetryCantons}>Reintentar cantones</button></div> : <label>Cantón<select name="canton_id" required defaultValue=""><option value="" disabled>Selecciona un cantón</option>{cantons?.map((canton) => <option key={canton.id} value={canton.id}>{canton.name}</option>)}</select></label>}
      <label className="span-2">Dirección<textarea name="address" rows={2} placeholder="Referencia física" /></label>
      <label>Obras asociadas<select name="project_ids" multiple>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
      <label>Bodega predeterminada de<select name="default_project_id" defaultValue=""><option value="">Ninguna</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
      <Feedback error={create.error} />
      <div className="form-actions span-2"><button type="button" className="button ghost" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary" disabled={create.isPending || Boolean(cantonError)}>Guardar bodega</button></div>
    </form> : null}
    <div className="table-panel">
      {warehouseError ? <div className="inventory-query-error" role="alert"><span>No se pudieron cargar las bodegas. Reintenta para consultar o archivar una ubicación.</span><button type="button" className="button ghost" onClick={onRetryWarehouses}>Reintentar bodegas</button></div> : isLoading ? <LoadingBlock /> : warehouses?.length ? <div className="table-scroll"><table><thead><tr><th>Bodega</th><th>Obras asociadas</th><th>Dirección</th><th>Acción</th></tr></thead><tbody>{warehouses.map((warehouse) => <tr key={warehouse.id}><td><strong>{warehouse.name}</strong></td><td>{projects.filter((project) => warehouse.project_ids.includes(project.id)).map((project) => project.name).join(" · ") || "General"}</td><td>{warehouse.address || "Sin referencia"}</td><td>{archiveAction(warehouse)}</td></tr>)}</tbody></table></div> : <EmptyRows>Aún no hay bodegas. Crea la bodega central o vincula una ubicación a una obra.</EmptyRows>}
    </div>
  </div>;
}
