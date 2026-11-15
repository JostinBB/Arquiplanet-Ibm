import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { api } from "../../shared/api";
import { formatDecimalString, formatUsd, todayIso } from "../../shared/format";
import type { Project, ProjectDashboardRead } from "../../shared/types";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";


function percent(value: string | null): string {
  return value === null ? "N/D" : `${formatDecimalString(value, { maximumFractionDigits: 2 })}%`;
}

function dateLabel(value: string | null): string {
  if (!value) return "N/D";
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("es-EC", { day: "numeric", month: "short", year: "numeric" })
    .format(new Date(year, month - 1, day));
}

function delayLabel(days: number | null): string {
  if (days === null) return "N/D";
  if (days === 0) return "Sin retraso";
  return days > 0
    ? `${days} ${days === 1 ? "día" : "días"} de retraso`
    : `${Math.abs(days)} ${days === -1 ? "día" : "días"} de adelanto`;
}

function MissingAction({ warning, href, children }: { warning: boolean; href: string; children: string }) {
  return warning ? <a className="metric-action" href={href}>{children}</a> : null;
}

export function ProjectDashboard({ projectId }: { projectId: string }) {
  const asOf = todayIso();
  const project = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.get<Project>(`/projects/${projectId}`),
  });
  const dashboard = useQuery({
    queryKey: ["project-dashboard", projectId, asOf],
    queryFn: () => api.get<ProjectDashboardRead>(`/projects/${projectId}/dashboard?as_of=${asOf}`),
  });

  if (project.isLoading || dashboard.isLoading) return <section className="page-stack"><LoadingBlock /></section>;
  if (project.error || dashboard.error || !project.data || !dashboard.data) {
    return <section className="page-stack">
      <Feedback error={dashboard.error ?? project.error ?? new Error("No se pudo cargar el proyecto.")} />
      <a className="button ghost dashboard-back" href="/projects">Volver a proyectos</a>
    </section>;
  }

  const data = dashboard.data;
  const warnings = new Set(data.warning_codes);
  return <section className="page-stack project-dashboard">
    <PageHeader
      index={String(project.data.display_number).padStart(2, "0")}
      title={project.data.name}
      description={`${project.data.parish ? `${project.data.parish} · ` : ""}${project.data.canton}, ${project.data.province}`}
      actions={<a className="button ghost" href="/projects">Todas las obras</a>}
    />

    <nav className="project-module-rail" aria-label="Módulos de la obra">
      <a href="/budgets"><span>01</span>Presupuesto</a>
      <a href="/schedules"><span>02</span>Cronograma</a>
      <a href="/inventory"><span>03</span>Bodega</a>
      <a href="/analytics"><span>04</span>Análisis</a>
      <a href={`/projects/${projectId}/files`}><span>05</span>Archivos</a>
    </nav>

    <section className="project-metric-grid" aria-label="Resumen de la obra">
      <article className="project-metric primary-metric">
        <span>Presupuesto vigente</span>
        <strong>{data.budget_total_cents === null ? "N/D" : formatUsd(data.budget_total_cents)}</strong>
        <p>{data.budget_total_cents === null ? "Todavía no existe un presupuesto para esta obra." : "Total guardado en centavos de dólar."}</p>
        <MissingAction warning={warnings.has("BUDGET_MISSING")} href="/budgets">Crear presupuesto</MissingAction>
      </article>
      <article className="project-metric">
        <span>Avance físico</span><strong>{percent(data.physical_progress_percent)}</strong>
        <p>{data.physical_progress_percent === null ? "Necesita cronograma y avances registrados." : `Corte al ${dateLabel(data.as_of)}.`}</p>
        <MissingAction warning={warnings.has("SCHEDULE_MISSING")} href="/schedules">Crear cronograma</MissingAction>
      </article>
      <article className="project-metric">
        <span>Avance económico</span><strong>{percent(data.economic_progress_percent)}</strong>
        <p>{data.economic_progress_percent === null ? "Necesita presupuesto y costos reales." : "Costo real frente al presupuesto vigente."}</p>
      </article>
      <article className={`project-metric ${data.delay_days !== null && data.delay_days > 0 ? "late" : ""}`}>
        <span>Desviación de plazo</span><strong>{delayLabel(data.delay_days)}</strong>
        <p>{data.forecast_finish ? `Fin pronosticado: ${dateLabel(data.forecast_finish)}.` : "Guarda una línea base para comparar fechas."}</p>
        <MissingAction warning={warnings.has("BASELINE_MISSING")} href="/schedules">Guardar línea base</MissingAction>
      </article>
    </section>

    <div className="dashboard-detail-grid">
      <section className="dashboard-panel">
        <header><span>Frente inmediato</span><h2>Próximas actividades</h2></header>
        {data.upcoming_activities.length ? <div className="upcoming-list">
          {data.upcoming_activities.map((activity) => <article key={activity.id}>
            <div><strong>{activity.name}</strong>{activity.is_critical ? <span>Ruta crítica</span> : null}</div>
            <dl>
              <div><dt>Plan</dt><dd>{dateLabel(activity.planned_start)} — {dateLabel(activity.planned_finish)}</dd></div>
              <div><dt>Pronóstico</dt><dd>{dateLabel(activity.forecast_start)} — {dateLabel(activity.forecast_finish)}</dd></div>
            </dl>
          </article>)}
        </div> : <div className="dashboard-empty"><strong>Sin actividades próximas</strong><p>{warnings.has("SCHEDULE_MISSING") ? "Crea el cronograma para organizar la obra." : "No hay actividades pendientes en este corte."}</p></div>}
      </section>

      <section className="dashboard-panel">
        <header><span>Control</span><h2>Alertas y datos faltantes</h2></header>
        {data.alerts.length ? <div className="dashboard-alert-list">
          {data.alerts.map((alert) => <article className={alert.severity} key={alert.code}><strong>{alert.title}</strong><p>{alert.message}</p></article>)}
        </div> : <div className="dashboard-empty"><strong>Sin alertas calculadas</strong><p>El tablero no detectó desvíos con los datos disponibles.</p></div>}
        {data.warning_codes.length ? <ul className="dashboard-warning-list">
          {data.warning_codes.map((code) => <li key={code}>{code.replaceAll("_", " ")}</li>)}
        </ul> : null}
      </section>
    </div>
  </section>;
}

export function ProjectDashboardRoute() {
  const { projectId } = useParams();
  if (!projectId) return <Feedback error={new Error("No se indicó el proyecto.")} />;
  return <ProjectDashboard projectId={projectId} />;
}
