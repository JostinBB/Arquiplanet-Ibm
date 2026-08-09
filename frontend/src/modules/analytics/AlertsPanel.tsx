import type { AnalyticsAlert, AnalyticsWarning } from "../../shared/types";

export function AlertsPanel({ alerts, warnings }: { alerts: AnalyticsAlert[]; warnings: AnalyticsWarning[] }) {
  return <section className="analytics-alerts"><div className="table-title"><div><span>Revisión automática</span><h2>Alertas que requieren atención</h2></div><strong>{alerts.length + warnings.length}</strong></div>{alerts.length || warnings.length ? <div className="alert-list">{alerts.map((alert) => <article key={`${alert.code}-${alert.activity_id ?? "project"}`} className={alert.severity}><strong>{alert.title}</strong><p>{alert.message}</p></article>)}{warnings.map((warning) => <article key={warning.code} className="info"><strong>Dato pendiente</strong><p>{warning.message}</p></article>)}</div> : <div className="empty-rows">No hay alertas con la información registrada hasta este corte.</div>}</section>;
}
