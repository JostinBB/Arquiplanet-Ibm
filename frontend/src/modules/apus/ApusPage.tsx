import { useDeferredValue, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, copyApusToProject, exportSelectedApus } from "../../shared/api";
import { workClassifications } from "../../shared/catalogs";
import { todayIso } from "../../shared/format";
import { humanRecordLabel } from "../../shared/recordLabels";
import type { Apu, Project, Resource, Unit, WorkClassification } from "../../shared/types";
import { EmptyRows, Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { ApuEditor } from "./ApuEditor";
import { ApuLibraryToolbar, type LibraryContext } from "./ApuLibraryToolbar";

function apuListPath(context: LibraryContext, projectId: string, classification: "" | WorkClassification, status: string, search: string) {
  const params = new URLSearchParams();
  params.set("scope", context === "general" ? "general" : "project");
  if (context !== "general" && projectId) params.set("project_id", projectId);
  if (classification) params.set("classification", classification);
  if (status) params.set("status", status);
  if (status === "archived") params.set("include_archived", "true");
  if (search.trim()) params.set("q", search.trim());
  return `/apus?${params.toString()}`;
}

function traceParameter(name: string) {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get(name);
}

export function ApusPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(() => traceParameter("apu"));
  const [selectedVersionId, setSelectedVersionId] = useState<string | undefined>(() => traceParameter("version") ?? undefined);
  const [checked, setChecked] = useState<Set<string>>(() => new Set());
  const [context, setContext] = useState<LibraryContext>("general");
  const [sourceProjectId, setSourceProjectId] = useState("");
  const [currentProjectId, setCurrentProjectId] = useState("");
  const [classification, setClassification] = useState<"" | WorkClassification>("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const listProjectId = context === "project" ? currentProjectId : sourceProjectId;
  const listPath = apuListPath(context, listProjectId, classification, status, deferredSearch);

  const apus = useQuery({ queryKey: ["apus", listPath], queryFn: () => api.get<Apu[]>(listPath), enabled: context === "general" || Boolean(listProjectId) });
  const units = useQuery({ queryKey: ["units"], queryFn: () => api.get<Unit[]>("/units") });
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api.get<Resource[]>("/resources") });
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const detail = useQuery({ queryKey: ["apu", selected], queryFn: () => api.get<Apu>(`/apus/${selected}`), enabled: Boolean(selected) });
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Apu>("/apus", body),
    onSuccess: async (apu) => {
      setOpen(false);
      setSelected(apu.id);
      setSelectedVersionId(undefined);
      await queryClient.invalidateQueries({ queryKey: ["apus"] });
    },
  });
  const copy = useMutation({
    mutationFn: () => copyApusToProject({ source_apu_ids: [...checked], target_project_id: currentProjectId }),
    onSuccess: async () => {
      setChecked(new Set());
      await queryClient.invalidateQueries({ queryKey: ["apus"] });
    },
  });
  const exportApus = useMutation({
    mutationFn: () => exportSelectedApus({ apu_ids: [...checked] }),
    onSuccess: (blob) => {
      if (typeof URL.createObjectURL !== "function") return;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "apus-seleccionados.xlsx";
      anchor.click();
      URL.revokeObjectURL(url);
    },
  });

  function toggleChecked(apuId: string) {
    setChecked((current) => {
      const next = new Set(current);
      if (next.has(apuId)) next.delete(apuId); else next.add(apuId);
      return next;
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({
      name: data.get("name"),
      description: data.get("description") || null,
      output_unit_id: data.get("unit_id"),
      base_date: data.get("base_date"),
      classification: data.get("classification"),
      scope: context === "general" ? "general" : "project",
      project_id: context === "general" ? null : currentProjectId,
    });
  }

  const waitingForProject = context !== "general" && !listProjectId;

  return <section className="page-stack">
    <PageHeader index="04" title="APUs" description="Versiona cada análisis y congela los precios exactos usados en su publicación." actions={<button className="button primary" disabled={context === "other" || (context === "project" && !currentProjectId)} onClick={() => setOpen((value) => !value)}>Nuevo APU</button>} />
    {open ? <form className="editor-panel form-grid" onSubmit={submit}>
      <div className="panel-title"><span>Nuevo análisis</span><h2>Crear análisis</h2></div>
      <label>Nombre<input name="name" placeholder="Hormigón simple" required /></label>
      <label>Clasificación<select name="classification" required defaultValue=""><option value="">Selecciona…</option>{workClassifications.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
      <label>Unidad de salida<select name="unit_id" required defaultValue=""><option value="">Selecciona…</option>{units.data?.map((unit) => <option key={unit.id} value={unit.id}>{unit.symbol} — {unit.name}</option>)}</select></label>
      <label>Fecha base<input name="base_date" type="date" defaultValue={todayIso()} required /></label>
      <label className="span-2">Descripción<textarea name="description" rows={2} /></label>
      <Feedback error={create.error} />
      <div className="form-actions span-2"><button className="button ghost" type="button" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary">Crear borrador</button></div>
    </form> : null}
    <ApuLibraryToolbar context={context} projectId={sourceProjectId} classification={classification} status={status} search={search} destinationId={currentProjectId} projects={projects.data ?? []} selectedCount={checked.size} pending={copy.isPending || exportApus.isPending} onContextChange={(value) => { setContext(value); setSelected(null); setSelectedVersionId(undefined); setOpen(false); }} onProjectChange={setSourceProjectId} onClassificationChange={setClassification} onStatusChange={setStatus} onSearchChange={setSearch} onDestinationChange={setCurrentProjectId} onCopy={() => copy.mutate()} onExport={() => exportApus.mutate()} />
    <Feedback error={copy.error ?? exportApus.error} />
    {copy.isSuccess ? <p className="success-note" role="status">{copy.data.length} APU{copy.data.length === 1 ? "" : "s"} copiado{copy.data.length === 1 ? "" : "s"} al proyecto.</p> : null}
    <div className="apu-workspace">
      <aside className="apu-index table-panel">
        <div className="table-title"><div><span>Biblioteca</span><h2>Análisis</h2></div><strong>{apus.data?.length ?? 0}</strong></div>
        {apus.isLoading ? <LoadingBlock /> : apus.data?.length ? <div className="record-list">{apus.data.map((apu) => <article key={apu.id} className={selected === apu.id ? "active" : ""}>
          <label className="record-check"><input type="checkbox" disabled={apu.status !== "published"} checked={checked.has(apu.id)} onChange={() => toggleChecked(apu.id)} aria-label={`Seleccionar ${apu.name}`} /></label>
          <button type="button" onClick={() => { setSelected(apu.id); setSelectedVersionId(undefined); }}><span className="code-cell">{humanRecordLabel("APU", apu.display_number)}</span><strong>{apu.name}</strong><StatusBadge status={apu.status} /></button>
        </article>)}</div> : <EmptyRows>{waitingForProject ? "Selecciona un proyecto para consultar su biblioteca." : "No hay APUs para estos filtros."}</EmptyRows>}
      </aside>
      <section className="table-panel apu-detail">{detail.data ? <ApuEditor key={`${detail.data.id}:${detail.data.status}:${detail.data.versions?.map((version) => version.row_version).join(",")}`} initialApu={detail.data} initialVersionId={selectedVersionId} resources={resources.data ?? []} units={units.data ?? []} onChanged={() => Promise.all([
        queryClient.invalidateQueries({ queryKey: ["apu", selected] }),
        queryClient.invalidateQueries({ queryKey: ["apus"] }),
      ]).then(() => undefined)} /> : <div className="detail-empty"><span className="coordinate">Biblioteca de APUs</span><h2>Selecciona un análisis</h2><p>Revisa componentes, costo directo y estado de publicación.</p></div>}</section>
    </div>
  </section>;
}
