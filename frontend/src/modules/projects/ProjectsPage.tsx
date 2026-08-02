import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { todayIso } from "../../shared/format";
import { humanRecordLabel } from "../../shared/recordLabels";
import type { Canton, Parish, Project } from "../../shared/types";
import { Feedback, LoadingBlock, EmptyRows } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { getPreferredCantonId, rememberCantonId } from "./lastLocation";


const initialForm = {
  name: "",
  description: "",
  cantonId: "",
  parishId: "",
  baseDate: todayIso(),
};

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [success, setSuccess] = useState("");
  const [form, setForm] = useState(initialForm);
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const cantons = useQuery({
    queryKey: ["locations", "cantons", "Azuay"],
    queryFn: () => api.get<Canton[]>("/locations/cantons?province=Azuay"),
  });
  const parishes = useQuery({
    queryKey: ["locations", "parishes", form.cantonId],
    queryFn: () => api.get<Parish[]>(`/locations/cantons/${form.cantonId}/parishes`),
    enabled: Boolean(form.cantonId),
  });

  useEffect(() => {
    if (cantons.data?.length && !form.cantonId) {
      setForm((current) => ({ ...current, cantonId: getPreferredCantonId(cantons.data) }));
    }
  }, [cantons.data, form.cantonId]);

  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Project>("/projects", body),
    onSuccess: async (project) => {
      rememberCantonId(form.cantonId);
      setSuccess(`${humanRecordLabel("Proyecto", project.display_number)} creado.`);
      setOpen(false);
      setForm({ ...initialForm, cantonId: form.cantonId });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
  const remove = useMutation({
    mutationFn: (project: Project) => api.delete(`/projects/${project.id}`),
    onSuccess: async (_result, project) => {
      setSuccess(`${project.name} se eliminó por completo.`);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function showForm() {
    const cantonId = cantons.data?.length ? getPreferredCantonId(cantons.data) : "";
    setForm({ ...initialForm, cantonId });
    setSuccess("");
    create.reset();
    setOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate({
      name: form.name.trim(),
      description: form.description.trim() || null,
      canton_id: form.cantonId,
      parish_id: form.parishId || null,
      base_date: form.baseDate,
    });
  }

  function deleteProject(project: Project) {
    const confirmed = window.confirm(
      `¿Eliminar ${project.name}? También se borrarán sus presupuestos y APUs propios. Esta acción no se puede deshacer.`,
    );
    if (confirmed) remove.mutate(project);
  }

  return <section className="page-stack">
    <PageHeader
      index="01"
      title="Proyectos"
      description="Crea una obra y continúa directo con sus costos."
      actions={<button className="button primary" onClick={showForm}>Nuevo proyecto</button>}
    />
    <Feedback success={success} error={remove.error} />

    {open ? <form className="editor-panel project-form" onSubmit={submit}>
      <div className="panel-title"><span>Nueva obra</span><h2>Datos principales</h2></div>
      <label>Nombre del proyecto
        <input
          autoFocus
          name="name"
          required
          value={form.name}
          onChange={(event) => setForm({ ...form, name: event.target.value })}
          placeholder="Casa Bellavista"
        />
      </label>
      <label>Ciudad o cantón
        <select
          name="canton_id"
          required
          value={form.cantonId}
          onChange={(event) => setForm({ ...form, cantonId: event.target.value, parishId: "" })}
        >
          <option value="" disabled>Selecciona una ciudad</option>
          {cantons.data?.map((canton) => <option key={canton.id} value={canton.id}>{canton.name}</option>)}
        </select>
      </label>
      {parishes.data?.length ? <label>Parroquia <span className="optional-label">Opcional</span>
        <select
          name="parish_id"
          value={form.parishId}
          onChange={(event) => setForm({ ...form, parishId: event.target.value })}
        >
          <option value="">Sin especificar</option>
          {parishes.data.map((parish) => <option key={parish.id} value={parish.id}>{parish.name}</option>)}
        </select>
      </label> : null}
      <label>Fecha de inicio de precios
        <input
          name="base_date"
          type="date"
          required
          value={form.baseDate}
          onChange={(event) => setForm({ ...form, baseDate: event.target.value })}
        />
      </label>
      <label className="span-2">Descripción <span className="optional-label">Opcional</span>
        <textarea
          name="description"
          rows={2}
          value={form.description}
          onChange={(event) => setForm({ ...form, description: event.target.value })}
          placeholder="Vivienda unifamiliar de dos plantas"
        />
      </label>
      <Feedback error={create.error} />
      <div className="form-actions span-2">
        <button className="button ghost" type="button" onClick={() => setOpen(false)}>Cancelar</button>
        <button className="button primary" disabled={create.isPending || !form.cantonId}>Crear proyecto</button>
      </div>
    </form> : null}

    <div className="project-register">
      <div className="table-title"><div><span>Tus obras</span><h2>Proyectos activos</h2></div><strong>{projects.data?.length ?? 0}</strong></div>
      {projects.isLoading ? <LoadingBlock /> : projects.data?.length ? <div className="project-card-list">
        {projects.data.map((project) => <article className="project-card" key={project.id}>
          <div className="project-number" aria-label={humanRecordLabel("Proyecto", project.display_number)}>
            <span>Proyecto</span><strong>{String(project.display_number).padStart(2, "0")}</strong>
          </div>
          <div className="project-card-main">
            <div><h3>{project.name}</h3><p>{project.description || "Sin descripción"}</p></div>
            <StatusBadge status={project.status} />
            <dl>
              <div><dt>Ubicación</dt><dd>{project.canton}, {project.province}</dd></div>
              <div><dt>Fecha base</dt><dd>{project.base_date}</dd></div>
            </dl>
          </div>
          <div className="project-card-actions">
            <button
              className="text-button danger-text"
              type="button"
              aria-label={`Eliminar ${project.name}`}
              disabled={remove.isPending}
              onClick={() => deleteProject(project)}
            >Eliminar</button>
          </div>
        </article>)}
      </div> : <EmptyRows>Crea tu primer proyecto para empezar.</EmptyRows>}
    </div>
  </section>;
}
