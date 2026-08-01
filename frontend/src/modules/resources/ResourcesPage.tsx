import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { formatUsd } from "../../shared/format";
import type { Resource, ResourcePrice, Unit } from "../../shared/types";
import { Feedback, LoadingBlock, EmptyRows } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { PriceForm } from "./PricesPanel";

const categoryLabels: Record<string, string> = { material: "Material", labor: "Mano de obra", equipment: "Equipo", transport: "Transporte", auxiliary: "Auxiliar" };

export function ResourcesPage({ pricesOnly = false }: { pricesOnly?: boolean }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api.get<Resource[]>("/resources") });
  const units = useQuery({ queryKey: ["units"], queryFn: () => api.get<Unit[]>("/units") });
  const prices = useQuery({ queryKey: ["prices", selected], queryFn: () => api.get<ResourcePrice[]>(`/resources/${selected}/prices`), enabled: Boolean(selected) });
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Resource>("/resources", body),
    onSuccess: async () => { setOpen(false); await queryClient.invalidateQueries({ queryKey: ["resources"] }); },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget);
    create.mutate({ code: data.get("code"), name: data.get("name"), category: data.get("category"), unit_id: data.get("unit_id"), description: data.get("description") || null });
  }
  const unitMap = new Map(units.data?.map((unit) => [unit.id, unit]));
  const selectedResource = resources.data?.find((resource) => resource.id === selected);

  return <section className="page-stack">
    <PageHeader index={pricesOnly ? "03" : "02"} title={pricesOnly ? "Precios" : "Recursos"} description={pricesOnly ? "Cada precio conserva fuente, proveedor, ubicación y vigencia." : "Banco reutilizable de materiales, mano de obra, equipos y transporte."} actions={!pricesOnly ? <button className="button primary" onClick={() => setOpen((value) => !value)}>Nuevo recurso</button> : undefined} />
    {open ? <form className="editor-panel form-grid" onSubmit={submit}>
      <div className="panel-title"><span>RSC / ALTA</span><h2>Registrar recurso</h2></div>
      <label>Código<input name="code" required placeholder="MAT-001" /></label><label>Nombre<input name="name" required placeholder="Cemento Portland" /></label>
      <label>Categoría<select name="category" defaultValue="material">{Object.entries(categoryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Unidad<select name="unit_id" required defaultValue=""><option value="" disabled>Selecciona una unidad</option>{units.data?.map((unit) => <option key={unit.id} value={unit.id}>{unit.symbol} — {unit.name}</option>)}</select></label>
      <label className="span-2">Descripción<textarea name="description" rows={2} /></label><Feedback error={create.error} />
      <div className="form-actions span-2"><button type="button" className="button ghost" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary">Guardar recurso</button></div>
    </form> : null}
    <div className="split-workspace">
      <div className="table-panel">
        <div className="table-title"><div><span>Banco local</span><h2>{pricesOnly ? "Selecciona un recurso" : "Recursos activos"}</h2></div><strong>{resources.data?.length ?? 0}</strong></div>
        {resources.isLoading ? <LoadingBlock /> : resources.data?.length ? <div className="table-scroll"><table><thead><tr><th>Código</th><th>Recurso</th><th>Categoría</th><th>Unidad</th><th>Acción</th></tr></thead><tbody>{resources.data.map((resource) => <tr key={resource.id} className={selected === resource.id ? "selected-row" : ""}><td className="code-cell">{resource.code}</td><td><strong>{resource.name}</strong><small>{resource.description}</small></td><td>{categoryLabels[resource.category]}</td><td className="code-cell">{unitMap.get(resource.unit_id)?.symbol ?? "…"}</td><td><button className="text-button" onClick={() => setSelected(resource.id)}>Ver precios</button></td></tr>)}</tbody></table></div> : <EmptyRows>Registra unidades y luego crea el primer recurso.</EmptyRows>}
      </div>
      <aside className="detail-panel">
        {selectedResource ? <><div className="panel-title"><span>{selectedResource.code} / CUENCA</span><h2>{selectedResource.name}</h2></div><PriceForm resourceId={selectedResource.id} onSaved={() => queryClient.invalidateQueries({ queryKey: ["prices", selected] })} /><div className="price-history"><h3>Historial exacto</h3>{prices.data?.map((price) => <article key={price.id}><strong>{formatUsd(price.amount_cents)}</strong><span>{price.source}</span><small>{price.captured_at} · {price.canton ?? "Sin cantón"}</small></article>)}{prices.data?.length === 0 ? <EmptyRows>Aún no hay precios registrados.</EmptyRows> : null}</div></> : <div className="detail-empty"><span className="coordinate">RSC / $</span><h2>Selecciona un recurso</h2><p>Consulta su historial o registra una cotización exacta.</p></div>}
      </aside>
    </div>
  </section>;
}
