import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { api } from "../../shared/api";
import { humanRecordLabel } from "../../shared/recordLabels";
import type { Project, ProjectOnboardingResult } from "../../shared/types";
import { Feedback, LoadingBlock, EmptyRows } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { ProjectWizard } from "./ProjectWizard";


export function ProjectsPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [success, setSuccess] = useState("");
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const remove = useMutation({
    mutationFn: (project: Project) => api.delete(`/projects/${project.id}`),
    onSuccess: async (_result, project) => {
      setSuccess(`${project.name} se eliminó por completo.`);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function showForm() {
    setSuccess("");
    setOpen(true);
  }

  async function projectCreated(result: ProjectOnboardingResult) {
    setSuccess(`${humanRecordLabel("Proyecto", result.project.display_number)} creado con su calendario${result.initial_budget_id ? " y presupuesto inicial" : ""}.`);
    setOpen(false);
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    navigate(`/projects/${result.project.id}`);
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
      description="Abre una obra o crea su ficha completa en cuatro pasos."
      actions={<button className="button primary" onClick={showForm}>Nuevo proyecto</button>}
    />
    <Feedback success={success} error={remove.error} />

    {open ? <ProjectWizard onCancel={() => setOpen(false)} onCreated={(result) => { void projectCreated(result); }} /> : null}

    <div className="project-register">
      <div className="table-title"><div><span>Tus obras</span><h2>Proyectos activos</h2></div><strong>{projects.data?.length ?? 0}</strong></div>
      {projects.isLoading ? <LoadingBlock /> : projects.data?.length ? <div className="project-card-list">
        {projects.data.map((project) => <article className="project-card" key={project.id}>
          <div className="project-number" aria-label={humanRecordLabel("Proyecto", project.display_number)}>
            <span>Proyecto</span><strong>{String(project.display_number).padStart(2, "0")}</strong>
          </div>
          <div className="project-card-main">
            <div><h3><a href={`/projects/${project.id}`}>{project.name}</a></h3><p>{project.description || "Sin descripción"}</p></div>
            <StatusBadge status={project.status} />
            <dl>
              <div><dt>Ubicación</dt><dd>{project.parish ? `${project.parish}, ` : ""}{project.canton}, {project.province}</dd></div>
              <div><dt>Cliente</dt><dd>{project.client?.name ?? "Perfil pendiente"}</dd></div>
              <div><dt>Responsable</dt><dd>{project.responsible_name ?? "Perfil pendiente"}</dd></div>
              <div><dt>Fecha base</dt><dd>{project.base_date}</dd></div>
            </dl>
          </div>
          <div className="project-card-actions">
            <a className="text-button" href={`/projects/${project.id}`}>Abrir proyecto</a>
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
