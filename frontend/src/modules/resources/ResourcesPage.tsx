import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { formatUsd } from "../../shared/format";
import { humanRecordLabel } from "../../shared/recordLabels";
import type { Resource, ResourcePrice, Unit } from "../../shared/types";
import { Feedback, LoadingBlock, EmptyRows } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { PriceForm } from "./PricesPanel";

const categories = [
  { value: "material", label: "Material", plural: "Materiales" },
  { value: "labor", label: "Mano de obra", plural: "Mano de obra" },
  { value: "equipment", label: "Equipo", plural: "Equipos" },
  { value: "transport", label: "Transporte", plural: "Transporte" },
  { value: "auxiliary", label: "Auxiliar", plural: "Auxiliares" },
] as const;

const categoryLabels: Record<string, string> = Object.fromEntries(categories.map(({ value, label }) => [value, label]));

export function ResourcesPage({ pricesOnly = false }: { pricesOnly?: boolean }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [category, setCategory] = useState("all");
  const [unitId, setUnitId] = useState("");
  const [createdName, setCreatedName] = useState<string | null>(null);
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api.get<Resource[]>("/resources") });
  const units = useQuery({ queryKey: ["units"], queryFn: () => api.get<Unit[]>("/units") });
  const prices = useQuery({ queryKey: ["prices", selected], queryFn: () => api.get<ResourcePrice[]>(`/resources/${selected}/prices`), enabled: Boolean(selected) });
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Resource>("/resources", body),
    onSuccess: async (resource) => {
      setCreatedName(resource.name);
      setOpen(false);
      setUnitId("");
      await queryClient.invalidateQueries({ queryKey: ["resources"] });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({ name: data.get("name"), category: data.get("category"), unit_id: data.get("unit_id"), description: data.get("description") || null });
  }

  const unitMap = new Map(units.data?.map((unit) => [unit.id, unit]));
  const selectedResource = resources.data?.find((resource) => resource.id === selected);
  const selectedUnit = unitMap.get(unitId);
  const counts = useMemo(() => Object.fromEntries(categories.map(({ value }) => [value, resources.data?.filter((resource) => resource.category === value).length ?? 0])), [resources.data]);
  const visibleResources = category === "all" ? resources.data : resources.data?.filter((resource) => resource.category === category);
  const priceGroups = useMemo(() => {
    const grouped = new Map<string, ResourcePrice[]>();
    for (const price of prices.data ?? []) {
      const current = grouped.get(price.captured_at) ?? [];
      current.push(price);
      grouped.set(price.captured_at, current);
    }
    return [...grouped.entries()].sort(([left], [right]) => right.localeCompare(left));
  }, [prices.data]);

  return <section className="page-stack">
    <PageHeader index={pricesOnly ? "03" : "02"} title={pricesOnly ? "Precios" : "Recursos"} description={pricesOnly ? "Cada precio conserva fuente, proveedor, ubicación y vigencia." : "Banco reutilizable de materiales, mano de obra, equipos y transporte."} actions={!pricesOnly ? <button className="button primary" onClick={() => setOpen((value) => !value)}>Nuevo recurso</button> : undefined} />
    {createdName ? <p className="success-note" role="status"><strong>{createdName}</strong> se creó correctamente.</p> : null}
    {open ? <form className="editor-panel form-grid" onSubmit={submit}>
      <div className="panel-title"><span>Nuevo registro</span><h2>Registrar recurso</h2></div>
      <label>Nombre<input name="name" required placeholder="Cemento Portland" /></label>
      <label>Categoría<select name="category" defaultValue="material">{categories.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Unidad<select name="unit_id" required value={unitId} onChange={(event) => setUnitId(event.target.value)}><option value="" disabled>Selecciona una unidad</option>{units.data?.map((unit) => <option key={unit.id} value={unit.id}>{unit.symbol} — {unit.name}</option>)}</select>{selectedUnit ? <small className="field-helper">El precio corresponde a 1 {selectedUnit.symbol}.</small> : null}</label>
      <label className="span-2">Descripción<textarea name="description" rows={2} /></label><Feedback error={create.error} />
      <div className="form-actions span-2"><button type="button" className="button ghost" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary">Guardar recurso</button></div>
    </form> : null}
    <div className="split-workspace">
      <div className="table-panel">
        <div className="table-title"><div><span>Banco local</span><h2>{pricesOnly ? "Selecciona un recurso" : "Recursos activos"}</h2></div><strong>{visibleResources?.length ?? 0}</strong></div>
        <div className="category-filters" role="group" aria-label="Filtrar recursos por categoría">
          <button type="button" aria-pressed={category === "all"} onClick={() => setCategory("all")}>Todos {resources.data?.length ?? 0}</button>
          {categories.map(({ value, plural }) => <button type="button" key={value} aria-pressed={category === value} onClick={() => setCategory(value)}>{plural} {counts[value]}</button>)}
        </div>
        {resources.isLoading ? <LoadingBlock /> : visibleResources?.length ? <div className="table-scroll"><table><thead><tr><th>Recurso</th><th>Categoría</th><th>Unidad</th><th>Acción</th></tr></thead><tbody>{visibleResources.map((resource) => <tr key={resource.id} className={selected === resource.id ? "selected-row" : ""}><td><strong>{resource.name}</strong><small>{resource.description}</small></td><td>{categoryLabels[resource.category]}</td><td className="code-cell">{unitMap.get(resource.unit_id)?.symbol ?? "…"}</td><td><button className="text-button" onClick={() => setSelected(resource.id)}>Ver precios</button></td></tr>)}</tbody></table></div> : <EmptyRows>{resources.data?.length ? "No hay recursos en esta categoría." : "Registra unidades y luego crea el primer recurso."}</EmptyRows>}
      </div>
      <aside className="detail-panel">
        {selectedResource ? <><div className="panel-title"><span>{humanRecordLabel("Recurso", selectedResource.display_number)} · Cuenca</span><h2>{selectedResource.name}</h2></div><PriceForm resourceId={selectedResource.id} unitSymbol={unitMap.get(selectedResource.unit_id)?.symbol} onSaved={() => queryClient.invalidateQueries({ queryKey: ["prices", selected] })} /><div className="price-history"><h3>Historial exacto</h3>{priceGroups.map(([capturedAt, group]) => <section className="price-history-group" key={capturedAt} aria-labelledby={`price-date-${capturedAt}`}><h4 id={`price-date-${capturedAt}`}>{capturedAt}</h4>{group.map((price) => <article key={price.id}><strong>{formatUsd(price.amount_cents)}</strong><span>{price.source}{price.supplier ? ` · ${price.supplier}` : ""}</span><small>{[price.canton, price.province, price.country].filter(Boolean).join(", ") || "Sin ubicación"} · vigente desde {price.valid_from}</small></article>)}</section>)}{prices.data?.length === 0 ? <EmptyRows>Aún no hay precios registrados.</EmptyRows> : null}</div></> : <div className="detail-empty"><span className="coordinate">Precios</span><h2>Selecciona un recurso</h2><p>Consulta su historial o registra una cotización exacta.</p></div>}
      </aside>
    </div>
  </section>;
}
