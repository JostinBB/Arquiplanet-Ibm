import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api } from "../../shared/api";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { formatDecimalString, todayIso } from "../../shared/format";
import type { ActivityActualState, Schedule, ScheduleForecast } from "../../shared/types";

const statusLabel: Record<ActivityActualState["status"], string> = {
  not_started: "No iniciada", in_progress: "En ejecución", suspended: "Suspendida", completed: "Terminada",
};

export function ScheduleCalendar({ schedule }: { schedule: Schedule }) {
  const statusDate = todayIso();
  const actual = useQuery({
    queryKey: ["schedule-actual", schedule.id, statusDate],
    queryFn: () => api.get<ActivityActualState[]>(`/schedules/${schedule.id}/actual-state?status_date=${statusDate}`),
  });
  const forecast = useQuery({
    queryKey: ["schedule-forecast", schedule.id, statusDate],
    queryFn: () => api.post<ScheduleForecast>(`/schedules/${schedule.id}/forecast`, { status_date: statusDate }),
  });
  const baseline = schedule.baselines.at(-1);

  if (actual.isLoading || forecast.isLoading) return <LoadingBlock />;
  if (actual.error || forecast.error) return <Feedback error={actual.error ?? forecast.error} />;

  return <section className="schedule-calendar-board" aria-label="Calendario planificado y real">
    <header className="calendar-board-head">
      <div><span className="eyebrow">Corte al {statusDate}</span><h2>Calendario de obra</h2><p>Cada fila compara lo contratado, el plan vigente y lo que realmente ocurrió.</p></div>
      <div className="forecast-finish"><span>Fin proyectado</span><strong>{forecast.data?.projected_finish ?? "Aún no calculable"}</strong><Link className="button copper" to={`/execution?project=${schedule.project_id}&date=${statusDate}`}>Registrar parte de hoy</Link></div>
    </header>
    <div className="calendar-legend" aria-label="Leyenda"><span className="baseline">Línea base</span><span className="planned">Plan vigente</span><span className="actual">Real y pronóstico</span></div>
    <div className="calendar-activity-list">{schedule.activities.map((activity) => {
      const base = baseline?.activities?.find((item) => item.activity_id === activity.id);
      const state = actual.data?.find((item) => item.activity_id === activity.id);
      const projected = forecast.data?.activities?.find((item) => item.activity_id === activity.id);
      return <article key={activity.id} className="calendar-activity-card">
        <div className="calendar-activity-name"><strong>{activity.name}</strong><span>{state ? statusLabel[state.status] : "Sin registro"}</span></div>
        <dl>
          <div className="baseline"><dt>Línea base</dt><dd>{base?.planned_start ?? "—"} → {base?.planned_finish ?? "—"}</dd></div>
          <div className="planned"><dt>Plan vigente</dt><dd>{activity.planned_start ?? "—"} → {activity.planned_finish ?? "—"}</dd></div>
          <div className="actual"><dt>Real y pronóstico</dt><dd>{state?.actual_start ?? projected?.forecast_start ?? "—"} → {state?.actual_finish ?? projected?.forecast_finish ?? "—"}</dd></div>
        </dl>
        <div className="calendar-progress"><span>Ejecutado: {formatDecimalString(state?.cumulative_quantity)}</span><span>Rendimiento observado: {formatDecimalString(state?.observed_productivity)}</span><span>{projected?.remaining_duration_days ?? "—"} días restantes</span></div>
      </article>;
    })}</div>
  </section>;
}
