import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { todayIso } from "../../shared/format";
import type { Project } from "../../shared/types";
import { Feedback, LoadingBlock, EmptyRows } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Project>("/projects", body),
    onSuccess: async () => { setOpen(false); await queryClient.invalidateQueries({ queryKey: ["projects"] }); },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({
      code: data.get("code"), name: data.get("name"), description: data.get("description") || null,
      country: "Ecuador", province: "Azuay", canton: data.get("canton") || "Cuenca",
      parish: data.get("parish") || null, currency: "USD", base_date: data.get("base_date"),
      default_indirect_rate: data.get("indirect_rate") || "0.000000", default_tax_rate: "0.130000",
    });
  }

  return <section className="page-stack">
    <PageHeader index="01" title="Proyectos" description="La obra es el contexto de ubicación, vigencia y moneda para cada costo." actions={<button className="button primary" onClick={() => setOpen((value) => !value)}>Nuevo proyecto</button>} />
    {open ? <form className="editor-panel form-grid" onSubmit={submit}>
      <div className="panel-title"><span>PRJ / ALTA</span><h2>Registrar proyecto</h2></div>
      <label>Código<input name="code" required placeholder="PRJ-001" /></label>
      <label>Nombre<input name="name" required placeholder="Casa Bellavista" /></label>
      <label>Cantón<input name="canton" defaultValue="Cuenca" required /></label>
      <label>Parroquia<input name="parish" placeholder="Sayausí" /></label>
      <label>Fecha base<input name="base_date" type="date" defaultValue={todayIso()} required /></label>
      <label>Indirectos predeterminados<input name="indirect_rate" inputMode="decimal" defaultValue="0.120000" /></label>
      <label className="span-2">Descripción<textarea name="description" rows={2} /></label>
      <Feedback error={create.error} />
      <div className="form-actions span-2"><button className="button ghost" type="button" onClick={() => setOpen(false)}>Cancelar</button><button className="button primary" disabled={create.isPending}>Guardar proyecto</button></div>
    </form> : null}
    <div className="table-panel">
      <div className="table-title"><div><span>Registro maestro</span><h2>Obras activas</h2></div><strong>{projects.data?.length ?? 0} proyectos</strong></div>
      {projects.isLoading ? <LoadingBlock /> : projects.data?.length ? <div className="table-scroll"><table><thead><tr><th>Código</th><th>Proyecto</th><th>Ubicación</th><th>Fecha base</th><th>Moneda</th><th>Estado</th></tr></thead><tbody>{projects.data.map((project) => <tr key={project.id}><td className="code-cell">{project.code}</td><td><strong>{project.name}</strong><small>{project.description}</small></td><td>{project.canton}, {project.province}</td><td>{project.base_date}</td><td className="code-cell">{project.currency}</td><td><StatusBadge status={project.status} /></td></tr>)}</tbody></table></div> : <EmptyRows>Crea el primer proyecto para iniciar el presupuesto.</EmptyRows>}
    </div>
  </section>;
}
