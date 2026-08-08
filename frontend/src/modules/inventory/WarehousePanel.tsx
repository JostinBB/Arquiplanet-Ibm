import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import type { Canton, Project, Warehouse } from "../../shared/types";
import { Feedback, EmptyRows, LoadingBlock } from "../../shared/components/Feedback";

export function WarehousePanel({ warehouses, projects, cantons, isLoading }: { warehouses?: Warehouse[]; projects: Project[]; cantons?: Canton[]; isLoading: boolean }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const create = useMutation({ mutationFn: (body: Record<string, unknown>) => api.post<Warehouse>("/warehouses", body), onSuccess: async () => { setOpen(false); await queryClient.invalidateQueries({ queryKey: ["warehouses"] }); } });
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const form = new FormData(event.currentTarget); const projectIds = form.getAll("project_ids").map(String); create.mutate({ name: form.get("name"), canton_id: form.get("canton_id"), address: form.get("address") || null, project_ids: projectIds, default_project_id: form.get("default_project_id") || null }); }
  return <div className="inventory-section">
    <div className="section-toolbar"><div><span className="eyebrow">Ubicaciones físicas</span><h2>Bodegas</h2></div><button className="button primary" onClick={() => setOpen((value) => !value)}>Nueva bodega</button></div>
    {open ? <form className="editor-panel inventory-form" onSubmit={submit}><div className="panel-title"><span>Ubicación estable</span><h2>Crear bodega</h2></div><label>Nombre<input name="name" required placeholder="Bodega central" /></label><label>Cantón<select name="canton_id" required defaultValue=""><option value="" disabled>Selecciona un cantón</option>{cantons?.map((canton) => <option key={canton.id} value={canton.id}>{canton.name}</option>)}</select></label><label className="span-2">Dirección<textarea name="address" rows={2} placeholder="Referencia física" /></label><label>Obras asociadas<select name="project_ids" multiple>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label>Bodega predeterminada de<select name="default_project_id" defaultValue=""><option value="">Ninguna</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><Feedback error={create.error} /><div className="form-actions span-2"><button type="button" className="button ghost" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary" disabled={create.isPending}>Guardar bodega</button></div></form> : null}
    <div className="table-panel">{isLoading ? <LoadingBlock /> : warehouses?.length ? <div className="table-scroll"><table><thead><tr><th>Bodega</th><th>Obras asociadas</th><th>Dirección</th></tr></thead><tbody>{warehouses.map((warehouse) => <tr key={warehouse.id}><td><strong>{warehouse.name}</strong></td><td>{projects.filter((project) => warehouse.project_ids.includes(project.id)).map((project) => project.name).join(" · ") || "General"}</td><td>{warehouse.address || "Sin referencia"}</td></tr>)}</tbody></table></div> : <EmptyRows>Aún no hay bodegas. Crea la bodega central o vincula una ubicación a una obra.</EmptyRows>}</div>
  </div>;
}
