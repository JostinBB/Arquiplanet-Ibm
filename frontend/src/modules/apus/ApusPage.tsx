import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { todayIso } from "../../shared/format";
import type { Apu, Resource, Unit } from "../../shared/types";
import { EmptyRows, Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { ApuEditor } from "./ApuEditor";

export function ApusPage() {
  const queryClient = useQueryClient(); const [open, setOpen] = useState(false); const [selected, setSelected] = useState<string | null>(null);
  const apus = useQuery({ queryKey: ["apus"], queryFn: () => api.get<Apu[]>("/apus") });
  const units = useQuery({ queryKey: ["units"], queryFn: () => api.get<Unit[]>("/units") });
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api.get<Resource[]>("/resources") });
  const detail = useQuery({ queryKey: ["apu", selected], queryFn: () => api.get<Apu>(`/apus/${selected}`), enabled: Boolean(selected) });
  const create = useMutation({ mutationFn: (body: Record<string, unknown>) => api.post<Apu>("/apus", body), onSuccess: async (apu) => { setOpen(false); setSelected(apu.id); await queryClient.invalidateQueries({ queryKey: ["apus"] }); } });
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const data = new FormData(event.currentTarget); create.mutate({ code: data.get("code"), name: data.get("name"), description: data.get("description") || null, output_unit_id: data.get("unit_id"), base_date: data.get("base_date") }); }
  return <section className="page-stack"><PageHeader index="04" title="APUs" description="Versiona cada análisis y congela los precios exactos usados en su publicación." actions={<button className="button primary" onClick={() => setOpen((value) => !value)}>Nuevo APU</button>} />
    {open ? <form className="editor-panel form-grid" onSubmit={submit}><div className="panel-title"><span>APU / ALTA</span><h2>Crear análisis</h2></div><label>Código<input name="code" placeholder="APU-001" required /></label><label>Nombre<input name="name" placeholder="Hormigón simple" required /></label><label>Unidad de salida<select name="unit_id" required defaultValue=""><option value="">Selecciona…</option>{units.data?.map((unit) => <option key={unit.id} value={unit.id}>{unit.symbol} — {unit.name}</option>)}</select></label><label>Fecha base<input name="base_date" type="date" defaultValue={todayIso()} required /></label><label className="span-2">Descripción<textarea name="description" rows={2} /></label><Feedback error={create.error} /><div className="form-actions span-2"><button className="button ghost" type="button" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary">Crear borrador</button></div></form> : null}
    <div className="apu-workspace"><aside className="apu-index table-panel"><div className="table-title"><div><span>Biblioteca</span><h2>Análisis</h2></div><strong>{apus.data?.length ?? 0}</strong></div>{apus.isLoading ? <LoadingBlock /> : apus.data?.length ? <div className="record-list">{apus.data.map((apu) => <button key={apu.id} className={selected === apu.id ? "active" : ""} onClick={() => setSelected(apu.id)}><span className="code-cell">{apu.code}</span><strong>{apu.name}</strong><StatusBadge status={apu.status} /></button>)}</div> : <EmptyRows>Crea el primer APU del banco.</EmptyRows>}</aside><section className="table-panel apu-detail">{detail.data ? <ApuEditor initialApu={detail.data} resources={resources.data ?? []} units={units.data ?? []} onChanged={() => queryClient.invalidateQueries({ queryKey: ["apu", selected] })} /> : <div className="detail-empty"><span className="coordinate">APU / V</span><h2>Selecciona un análisis</h2><p>Revisa componentes, costo directo y estado de publicación.</p></div>}</section></div>
  </section>;
}
