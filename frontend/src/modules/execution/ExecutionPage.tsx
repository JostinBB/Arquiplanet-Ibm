import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";

import { api } from "../../shared/api";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import type { Budget, DailyReport, Project, Schedule } from "../../shared/types";
import { DailyReportForm, type DailyReportPayload } from "./DailyReportForm";

export function ExecutionPage() {
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [projectId, setProjectId] = useState(() => searchParams.get("project") ?? localStorage.getItem("arquiplanet.execution.project") ?? "");
  const [creating, setCreating] = useState(false);
  const [success, setSuccess] = useState("");
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const schedules = useQuery({ queryKey: ["schedules"], queryFn: () => api.get<Schedule[]>("/schedules") });
  const selectedSchedule = schedules.data?.find((item) => item.project_id === projectId);
  const budget = useQuery({ queryKey: ["budget", selectedSchedule?.budget_id], enabled: Boolean(selectedSchedule), queryFn: () => api.get<Budget>(`/budgets/${selectedSchedule!.budget_id}`) });
  const reports = useQuery({ queryKey: ["daily-reports", projectId], enabled: Boolean(projectId), queryFn: () => api.get<DailyReport[]>(`/daily-reports?project_id=${projectId}`) });
  const budgetItems = useMemo(() => budget.data?.sections.flatMap((section) => section.items) ?? [], [budget.data]);
  useEffect(() => { if (projectId) localStorage.setItem("arquiplanet.execution.project", projectId); }, [projectId]);
  const publish = useMutation({
    mutationFn: async (payload: DailyReportPayload) => {
      const draft = await api.post<DailyReport>("/daily-reports", payload);
      return api.post<DailyReport>(`/daily-reports/${draft.id}/publish`);
    },
    onSuccess: async () => { setCreating(false); setSuccess("Parte publicado. El cronograma y los indicadores ya usan este avance."); await queryClient.invalidateQueries({ queryKey: ["daily-reports", projectId] }); },
  });
  const correct = useMutation({
    mutationFn: (reportId: string) => api.post<DailyReport>(`/daily-reports/${reportId}/correct`, { reason: "Corrección iniciada desde Ejecución" }),
    onSuccess: async () => { setSuccess("Corrección creada como borrador. El parte original se conserva hasta publicar el cambio."); await queryClient.invalidateQueries({ queryKey: ["daily-reports", projectId] }); },
  });

  function chooseProject(value: string) { setProjectId(value); setCreating(false); setSuccess(""); }

  return <section className="page-stack execution-page">
    <PageHeader index="07" title="Ejecución" description="Registra lo que ocurrió hoy; el sistema actualiza avance, costo real y pronóstico." actions={<button className="button primary" disabled={!selectedSchedule} onClick={() => { setCreating(true); setSuccess(""); }}>Nuevo parte</button>} />
    <div className="execution-scope"><label>Obra<select value={projectId} onChange={(event) => chooseProject(event.target.value)}><option value="">Selecciona una obra</option>{projects.data?.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><div><span>Cronograma vinculado</span><strong>{selectedSchedule?.name ?? (projectId ? "Falta crear el cronograma" : "Selecciona una obra")}</strong></div></div>
    <Feedback error={projects.error ?? schedules.error ?? reports.error ?? budget.error ?? publish.error ?? correct.error} success={success} />
    {projects.isLoading || schedules.isLoading ? <LoadingBlock /> : null}
    {projectId && !selectedSchedule ? <div className="empty-state compact"><div><p className="eyebrow">Paso previo</p><h2>Crea el cronograma de esta obra</h2><p>El parte necesita actividades para saber dónde sumar cantidades y costos.</p></div></div> : null}
    {creating && selectedSchedule ? <DailyReportForm projectId={projectId} schedule={selectedSchedule} budgetItems={budgetItems} initialDate={searchParams.get("date") ?? undefined} isSaving={publish.isPending} onCancel={() => setCreating(false)} onPublish={(payload) => publish.mutate(payload)} /> : null}
    {!creating && projectId && selectedSchedule ? <section className="execution-ledger"><div className="table-title"><div><span>Libro diario</span><h2>Partes de la obra</h2></div><strong>{reports.data?.length ?? 0}</strong></div>{reports.isLoading ? <LoadingBlock /> : reports.data?.length ? <div className="daily-card-list">{reports.data.map((report) => <article key={report.id} className={`daily-card ${report.status}`}><div className="daily-date"><span>{report.report_date.slice(8, 10)}</span><small>{report.report_date.slice(5, 7)}/{report.report_date.slice(0, 4)}</small></div><div><span className={`inventory-status ${report.status === "published" ? "posted" : report.status}`}>{report.status === "published" ? "Publicado" : report.status === "corrected" ? "Corregido" : "Borrador"}</span><h3>{report.responsible}</h3><p>{report.activities.length} actividades · {report.weather} · {report.working_hours} h</p></div><div>{report.status === "published" ? <button type="button" className="text-button" onClick={() => correct.mutate(report.id)} disabled={correct.isPending}>Crear corrección</button> : null}</div></article>)}</div> : <div className="empty-rows">Todavía no hay partes. Crea el primero al finalizar la jornada.</div>}</section> : null}
  </section>;
}
