import { useState, type CSSProperties, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../shared/api";
import { Feedback } from "../../shared/components/Feedback";
import { normalizeDecimal } from "../../shared/format";
import type { Schedule, ScheduleActivity, ScheduleDependencyType } from "../../shared/types";

const activityName = (schedule: Schedule, id: string) => schedule.activities.find((item) => item.id === id)?.name ?? "Actividad";
const dayInUtc = (date: string) => Math.floor(Date.parse(`${date}T00:00:00Z`) / 86_400_000);

function barStyle(start: string, finish: string, firstDay: number, totalDays: number): CSSProperties {
  const startDay = dayInUtc(start);
  const finishDay = dayInUtc(finish);
  return {
    left: `${((startDay - firstDay) / totalDays) * 100}%`,
    width: `${(Math.max(1, finishDay - startDay + 1) / totalDays) * 100}%`,
  };
}

function hierarchyDepth(schedule: Schedule, activity: ScheduleActivity): number {
  let depth = 0;
  let parentId = activity.parent_id;
  const visited = new Set<string>();
  while (parentId && !visited.has(parentId)) {
    visited.add(parentId);
    depth += 1;
    parentId = schedule.activities.find((item) => item.id === parentId)?.parent_id ?? null;
  }
  return depth;
}

export function GanttPanel({ schedule }: { schedule: Schedule }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["schedules"] });
  const initialActivity = schedule.activities.find(() => true);
  const initialBaseline = schedule.baselines.find(() => true);
  const [activityId, setActivityId] = useState(initialActivity?.id ?? "");
  const [durationMode, setDurationMode] = useState<"manual" | "productivity">(initialActivity?.duration_source === "productivity" ? "productivity" : "manual");
  const [baselineId, setBaselineId] = useState(initialBaseline?.id ?? "");
  const [newActivityType, setNewActivityType] = useState<"activity" | "milestone">("activity");
  const [validationError, setValidationError] = useState<Error | null>(null);
  const [activityValidationError, setActivityValidationError] = useState<Error | null>(null);
  const activity = schedule.activities.find((item) => item.id === activityId) ?? schedule.activities.find(() => true);
  const visibleBaseline = schedule.baselines.find((item) => item.id === baselineId);

  const update = useMutation({ mutationFn: ({ item, body }: { item: ScheduleActivity; body: Record<string, unknown> }) => api.patch(`/schedules/${schedule.id}/activities/${item.id}`, body), onSuccess: refresh });
  const createActivity = useMutation({ mutationFn: (body: Record<string, unknown>) => api.post(`/schedules/${schedule.id}/activities`, body), onSuccess: refresh });
  const dependency = useMutation({ mutationFn: (body: Record<string, unknown>) => api.post(`/schedules/${schedule.id}/dependencies`, body), onSuccess: refresh });
  const removeDependency = useMutation({ mutationFn: (id: string) => api.delete(`/schedules/${schedule.id}/dependencies/${id}`), onSuccess: refresh });
  const recalculate = useMutation({ mutationFn: () => api.post(`/schedules/${schedule.id}/recalculate`), onSuccess: refresh });
  const baseline = useMutation({ mutationFn: (body: Record<string, unknown>) => api.post(`/schedules/${schedule.id}/baselines`, body), onSuccess: refresh });

  const timelineDates = [
    ...schedule.activities.flatMap((item) => [item.planned_start, item.planned_finish]),
    ...(visibleBaseline?.activities.flatMap((item) => [item.planned_start, item.planned_finish]) ?? []),
  ].filter((item): item is string => Boolean(item));
  const timelineDays = timelineDates.map(dayInUtc);
  const firstDay = timelineDays.length ? Math.min(...timelineDays) : dayInUtc(schedule.start_date);
  const lastDay = timelineDays.length ? Math.max(...timelineDays) : firstDay;
  const totalDays = Math.max(1, lastDay - firstDay + 1);

  function chooseActivity(id: string) {
    const nextActivity = schedule.activities.find((item) => item.id === id);
    setActivityId(id);
    setDurationMode(nextActivity?.duration_source === "productivity" ? "productivity" : "manual");
    setValidationError(null);
  }

  function saveDuration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activity) return;
    const data = new FormData(event.currentTarget);
    try {
      let body: Record<string, unknown>;
      if (durationMode === "manual") {
        const days = Number(data.get("duration_days"));
        const minimum = activity.activity_type === "milestone" ? 0 : 1;
        if (!Number.isInteger(days) || days < minimum) throw new Error(activity.activity_type === "milestone" ? "Un hito dura cero días." : "Una actividad debe durar al menos un día.");
        body = { row_version: activity.row_version, duration_days: days, daily_productivity: null };
      } else {
        body = { row_version: activity.row_version, duration_days: null, daily_productivity: normalizeDecimal(String(data.get("daily_productivity") ?? "")), crews: Number(data.get("crews") || activity.crews) };
      }
      setValidationError(null);
      update.mutate({ item: activity, body });
    } catch (error) {
      setValidationError(error instanceof Error ? error : new Error("Revisa los datos de duración."));
    }
  }

  function submitActivity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      const rawQuantity = String(data.get("planned_quantity") ?? "");
      const rawDuration = String(data.get("duration_days") ?? "");
      const duration = newActivityType === "milestone" ? 0 : rawDuration ? Number(rawDuration) : null;
      if (newActivityType === "activity" && duration !== null && (!Number.isInteger(duration) || duration < 1)) throw new Error("Una actividad debe durar al menos un día.");
      setActivityValidationError(null);
      createActivity.mutate({
        name: data.get("name"),
        parent_id: data.get("parent_id") || null,
        activity_type: newActivityType,
        planned_quantity: newActivityType === "milestone" || !rawQuantity ? null : normalizeDecimal(rawQuantity),
        daily_productivity: null,
        crews: 1,
        duration_days: duration,
        sort_order: schedule.activities.length,
      });
    } catch (error) {
      setActivityValidationError(error instanceof Error ? error : new Error("Revisa los datos de la actividad."));
    }
  }

  function addDependency(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    dependency.mutate({
      predecessor_id: data.get("predecessor_id"),
      successor_id: data.get("successor_id"),
      dependency_type: data.get("dependency_type") as ScheduleDependencyType,
      lag_days: Number(data.get("lag_days") || 0),
    });
  }

  function saveBaseline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    baseline.mutate({ name: data.get("name"), reason: data.get("reason") });
  }

  return <div className="schedule-stack">
    <div className="table-panel schedule-panel">
      <div className="table-title"><div><span>Secuencia calculada</span><h2>Gantt de obra</h2></div><button type="button" className="button ghost" onClick={() => recalculate.mutate()} disabled={recalculate.isPending}>Recalcular fechas</button></div>
      <div className="table-scroll"><table><thead><tr><th>Actividad</th><th>Duración</th><th>Inicio</th><th>Fin</th><th>Condición</th></tr></thead><tbody>{schedule.activities.map((item) => <tr key={item.id}><td style={{ paddingLeft: `${16 + hierarchyDepth(schedule, item) * 20}px` }}><strong>{item.name}</strong>{item.activity_type === "milestone" ? <small>Hito</small> : null}</td><td>{item.duration_days === null ? <span className="missing-duration">Falta duración</span> : item.activity_type === "milestone" ? "Hito" : `${item.duration_days} días`}</td><td>{item.planned_start ?? "Por calcular"}</td><td>{item.planned_finish ?? "Por calcular"}</td><td>{item.is_critical ? "Ruta crítica" : item.total_float_days === null ? "Sin calcular" : `${item.total_float_days} días de holgura`}</td></tr>)}</tbody></table></div>
    </div>

    <section className="editor-panel schedule-timeline" role="region" aria-label="Línea temporal Gantt">
      <div className="schedule-timeline-heading"><div><span className="eyebrow">Fechas de trabajo</span><h2>Línea temporal</h2></div><label>Línea base visible<select value={baselineId} onChange={(event) => setBaselineId(event.target.value)} disabled={!schedule.baselines.length}><option value="">Sin comparación</option>{schedule.baselines.map((item) => <option key={item.id} value={item.id}>{item.name} · versión {item.number}</option>)}</select></label></div>
      <div className="schedule-timeline-scale"><span>{new Date(firstDay * 86_400_000).toISOString().slice(0, 10)}</span><span>{new Date(lastDay * 86_400_000).toISOString().slice(0, 10)}</span></div>
      <div className="schedule-timeline-rows">{schedule.activities.map((item) => {
        const baselineActivity = visibleBaseline?.activities.find((entry) => entry.activity_id === item.id);
        return <div className="schedule-timeline-row" key={item.id}>
          <strong style={{ paddingLeft: `${hierarchyDepth(schedule, item) * 16}px` }}>{item.name}</strong>
          <div className="schedule-timeline-track">
            {item.planned_start && item.planned_finish ? <span className={`schedule-timeline-bar${item.is_critical ? " critical" : ""}`} role="img" aria-label={`${item.name}: ${item.planned_start} a ${item.planned_finish}`} style={barStyle(item.planned_start, item.planned_finish, firstDay, totalDays)} /> : <span className="schedule-timeline-missing">Falta duración o recálculo</span>}
            {visibleBaseline && baselineActivity?.planned_start && baselineActivity.planned_finish ? <span className="schedule-timeline-baseline" role="img" aria-label={`Línea base ${visibleBaseline.name} para ${item.name}: ${baselineActivity.planned_start} a ${baselineActivity.planned_finish}`} style={barStyle(baselineActivity.planned_start, baselineActivity.planned_finish, firstDay, totalDays)} /> : null}
          </div>
        </div>;
      })}</div>
      <p className="schedule-timeline-legend"><span>Plan vigente</span>{visibleBaseline ? <span>Línea base: {visibleBaseline.name}</span> : null}</p>
    </section>

    <form className="editor-panel schedule-form" onSubmit={saveDuration} aria-label="Editar duración">
      <h3>Duración y rendimiento</h3>
      <label>Actividad para editar<select value={activity?.id ?? ""} onChange={(event) => chooseActivity(event.target.value)}>{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Modo de duración<select value={durationMode} onChange={(event) => { setDurationMode(event.target.value as "manual" | "productivity"); setValidationError(null); }} disabled={activity?.activity_type === "milestone"}><option value="manual">Manual</option><option value="productivity">Por rendimiento</option></select></label>
      {durationMode === "manual" ? <label>Duración manual<input name="duration_days" type="number" min={activity?.activity_type === "milestone" ? "0" : "1"} required defaultValue={activity?.duration_source === "productivity" ? "" : activity?.duration_days ?? ""} key={`${activity?.id}-duration`} /></label> : <><label>Rendimiento diario<input name="daily_productivity" inputMode="decimal" required defaultValue={activity?.daily_productivity ?? ""} key={`${activity?.id}-productivity`} /></label><label>Cuadrillas<input name="crews" type="number" min="1" required defaultValue={activity?.crews ?? 1} key={`${activity?.id}-crews`} /></label></>}
      <button className="button primary" disabled={update.isPending}>Guardar duración</button><Feedback error={validationError ?? update.error} />
    </form>

    <details className="editor-panel schedule-advanced">
      <summary>Opciones avanzadas del Gantt</summary>
      <p>Crea niveles, hitos o relaciones distintas de fin a inicio cuando la secuencia lo necesite.</p>
      <div className="schedule-editor-grid">
        <form className="schedule-form" onSubmit={submitActivity} aria-label="Crear actividad o hito">
          <h3>Nueva actividad o hito</h3>
          <label>Nombre de actividad<input name="name" required /></label>
          <label>Tipo de elemento<select value={newActivityType} onChange={(event) => setNewActivityType(event.target.value as "activity" | "milestone")}><option value="activity">Actividad</option><option value="milestone">Hito</option></select></label>
          <label>Actividad superior<select name="parent_id" defaultValue=""><option value="">Sin nivel superior</option>{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          {newActivityType === "activity" ? <><label>Cantidad planificada<input name="planned_quantity" inputMode="decimal" /></label><label>Duración manual inicial<input name="duration_days" type="number" min="1" /></label></> : <p className="schedule-note">El hito tendrá duración cero.</p>}
          <button className="button primary" disabled={createActivity.isPending}>Crear {newActivityType === "milestone" ? "hito" : "actividad"}</button>
          <Feedback error={activityValidationError ?? createActivity.error} />
        </form>
        <form className="schedule-form" onSubmit={addDependency} aria-label="Añadir dependencia">
          <h3>Dependencias</h3>
          <label>Predecesora<select name="predecessor_id" required defaultValue=""><option value="" disabled>Selecciona</option>{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Sucesora<select name="successor_id" required defaultValue=""><option value="" disabled>Selecciona</option>{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Tipo de dependencia<select name="dependency_type" defaultValue="FS"><option value="FS">Fin a inicio (FS)</option><option value="SS">Inicio a inicio (SS)</option><option value="FF">Fin a fin (FF)</option><option value="SF">Inicio a fin (SF)</option></select></label>
          <label>Desfase en días laborables<input name="lag_days" type="number" defaultValue="0" /></label>
          <button className="button primary" disabled={dependency.isPending}>Añadir dependencia</button><Feedback error={dependency.error} />
        </form>
      </div>
      {schedule.dependencies.length ? <div className="table-panel"><div className="table-scroll"><table><thead><tr><th>Predecesora</th><th>Sucesora</th><th>Relación</th><th>Acción</th></tr></thead><tbody>{schedule.dependencies.map((item) => <tr key={item.id}><td>{activityName(schedule, item.predecessor_id)}</td><td>{activityName(schedule, item.successor_id)}</td><td>{item.dependency_type}{item.lag_days ? ` · ${item.lag_days} días` : ""}</td><td><button type="button" className="text-button inventory-action-button" aria-label={`Eliminar dependencia ${activityName(schedule, item.predecessor_id)} a ${activityName(schedule, item.successor_id)}`} onClick={() => removeDependency.mutate(item.id)} disabled={removeDependency.isPending}>Eliminar</button></td></tr>)}</tbody></table></div><Feedback error={removeDependency.error} /></div> : null}
    </details>

    <form className="editor-panel schedule-form schedule-baseline" onSubmit={saveBaseline} aria-label="Guardar línea base"><h3>Línea base</h3><label>Nombre de línea base<input name="name" required /></label><label>Motivo de línea base<input name="reason" required /></label><button className="button primary" disabled={baseline.isPending}>Guardar línea base</button><span>{schedule.baselines.length ? `${schedule.baselines.length} línea base guardada` : "Aún no hay línea base."}</span><Feedback error={baseline.error ?? recalculate.error} /></form>
  </div>;
}
