import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { formatDecimalString, formatUsd, todayIso } from "../../shared/format";
import type { AnalyticsAlert, AnalyticsCurve, AnalyticsOverview, AnalyticsWarning, Project } from "../../shared/types";
import { AlertsPanel } from "./AlertsPanel";
import { MetricCard } from "./MetricCard";
import { SCurveChart } from "./SCurveChart";

const indexText = (value: string | null, kind: "schedule" | "cost") => value === null ? `Aún no hay ${kind === "schedule" ? "avance" : "costos"} suficiente` : Number(value) >= 1 ? (kind === "schedule" ? "En plazo" : "Costo eficiente") : (kind === "schedule" ? "Con atraso" : "Sobre el costo ganado");

export function AnalyticsPage() {
  const [projectId, setProjectId] = useState("");
  const [statusDate, setStatusDate] = useState(todayIso());
  const suffix = `status_date=${statusDate}`;
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<Project[]>("/projects") });
  const overview = useQuery({ queryKey: ["analytics-overview", projectId, statusDate], enabled: Boolean(projectId), queryFn: () => api.get<AnalyticsOverview>(`/analytics/projects/${projectId}/overview?${suffix}`) });
  const curve = useQuery({ queryKey: ["analytics-curve", projectId, statusDate], enabled: Boolean(projectId), queryFn: () => api.get<AnalyticsCurve>(`/analytics/projects/${projectId}/s-curve?${suffix}&bucket=week`) });
  const alerts = useQuery({ queryKey: ["analytics-alerts", projectId, statusDate], enabled: Boolean(projectId), queryFn: () => api.get<AnalyticsAlert[]>(`/analytics/projects/${projectId}/alerts?${suffix}`) });
  const productivity = useQuery({ queryKey: ["analytics-productivity", projectId, statusDate], enabled: Boolean(projectId), queryFn: () => api.get<Array<{ activity_id: string; activity_name: string; planned_productivity: string | null; observed_productivity: string | null; observations: number; performance_percent: string | null }>>(`/analytics/projects/${projectId}/productivity?${suffix}`) });
  const data = overview.data;
  const allWarnings: AnalyticsWarning[] = [...(data?.warnings ?? []), ...(curve.data?.warnings ?? [])].filter((item, index, list) => list.findIndex((other) => other.code === item.code) === index);
  const error = projects.error ?? overview.error ?? curve.error ?? alerts.error ?? productivity.error;

  return <section className="page-stack analytics-page"><PageHeader index="09" title="Analítica" description="Compara plan, avance y costo real con indicadores explicados para tomar decisiones." />
    <div className="analytics-scope"><label>Obra<select value={projectId} onChange={(event) => setProjectId(event.target.value)}><option value="">Selecciona una obra</option>{projects.data?.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label>Fecha de corte<input type="date" value={statusDate} onChange={(event) => setStatusDate(event.target.value)} /></label></div>
    <Feedback error={error} />{projectId && (overview.isLoading || curve.isLoading) ? <LoadingBlock /> : null}
    {data ? <><div className="analytics-metrics"><MetricCard label="Avance físico" value={`${formatDecimalString(data.physical_percent, { maximumFractionDigits: 2 })}%`} note="Trabajo ganado respecto al total presupuestado." /><MetricCard label="Rendimiento del plazo · SPI" value={data.earned_value.spi ? formatDecimalString(data.earned_value.spi, { maximumFractionDigits: 2 }) : "N/D"} note={indexText(data.earned_value.spi, "schedule")} tone={data.earned_value.spi && Number(data.earned_value.spi) < 1 ? "warning" : "good"} /><MetricCard label="Rendimiento del costo · CPI" value={data.earned_value.cpi ? formatDecimalString(data.earned_value.cpi, { maximumFractionDigits: 2 }) : "N/D"} note={indexText(data.earned_value.cpi, "cost")} tone={data.earned_value.cpi && Number(data.earned_value.cpi) < 1 ? "warning" : "good"} /><MetricCard label="Costo real · AC" value={formatUsd(data.earned_value.ac_cents)} note={`Fin proyectado: ${data.forecast.projected_finish ?? "aún no calculable"}`} /><MetricCard label="Plan a la fecha · PV" value={formatUsd(data.earned_value.pv_cents)} note="Valor que debía estar ejecutado al corte." /><MetricCard label="Trabajo ganado · EV" value={formatUsd(data.earned_value.ev_cents)} note="Valor presupuestado del trabajo realmente ejecutado." /><MetricCard label="Estimado al terminar · EAC" value={data.earned_value.eac_cents === null ? "N/D" : formatUsd(data.earned_value.eac_cents)} note="Proyección basada en el desempeño de costo actual." /><MetricCard label="Cumplimiento semanal · PPC" value={data.ppc_percent === null ? "N/D" : `${formatDecimalString(data.ppc_percent, { maximumFractionDigits: 2 })}%`} note={data.ppc_percent === null ? "Aún no hay PPC suficiente" : "Compromisos semanales cumplidos."} /></div>
      <SCurveChart points={curve.data?.points ?? []} />
      <div className="analytics-lower"><AlertsPanel alerts={alerts.data ?? data.alerts} warnings={allWarnings} /><section className="productivity-panel"><div className="table-title"><div><span>Aprendizaje de campo</span><h2>Rendimientos observados</h2></div></div>{productivity.data?.length ? <div className="table-scroll"><table><thead><tr><th>Actividad</th><th>Plan</th><th>Real</th><th>Desempeño</th></tr></thead><tbody>{productivity.data.map((row) => <tr key={row.activity_id}><td>{row.activity_name}</td><td>{formatDecimalString(row.planned_productivity)}</td><td>{formatDecimalString(row.observed_productivity)}</td><td>{row.performance_percent ? `${formatDecimalString(row.performance_percent, { maximumFractionDigits: 2 })}%` : "N/D"}</td></tr>)}</tbody></table></div> : <div className="empty-rows">Aún no hay suficientes jornadas para comparar rendimientos.</div>}</section></div>
      <details className="analytics-method"><summary>Cómo se calcula y qué significa</summary><p><strong>PV</strong> es lo planificado; <strong>EV</strong>, el valor presupuestado del avance real; <strong>AC</strong>, el costo real publicado.</p><p>SPI = EV ÷ PV y CPI = EV ÷ AC. Un índice igual o mayor que 1 es favorable. Si falta línea base, avance o costo, se muestra N/D.</p><p>Los resultados son descriptivos y explicables. No se entrena ningún modelo predictivo automático hasta disponer de suficientes obras comparables y datos auditados.</p></details></> : !projectId ? <div className="empty-state compact"><div><p className="eyebrow">Panel de ingeniería</p><h2>Elige una obra para analizarla</h2><p>Verás costo semanal, curva S, avance, productividad, alertas y pronóstico.</p></div></div> : null}
  </section>;
}
