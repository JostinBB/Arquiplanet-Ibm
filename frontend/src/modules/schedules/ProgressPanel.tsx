import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../shared/api";
import { Feedback } from "../../shared/components/Feedback";
import { formatDecimalString, normalizeDecimal, normalizePercentage, todayIso } from "../../shared/format";
import type { Schedule, ScheduleProgress } from "../../shared/types";

export function ProgressPanel({ schedule }: { schedule: Schedule }) {
  const queryClient = useQueryClient();
  const firstActivity = schedule.activities.find(() => true);
  const firstBaseline = schedule.baselines.find(() => true);
  const [activityId, setActivityId] = useState(firstActivity?.id ?? "");
  const [entryDate, setEntryDate] = useState(todayIso());
  const [quantity, setQuantity] = useState("");
  const [percent, setPercent] = useState("");
  const [observation, setObservation] = useState("");
  const [correctionId, setCorrectionId] = useState<string | null>(null);
  const [baselineId, setBaselineId] = useState(firstBaseline?.id ?? "");
  const [validationError, setValidationError] = useState<Error | null>(null);

  const record = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post(`/schedules/${schedule.id}/progress`, body),
    onSuccess: async () => {
      setCorrectionId(null);
      await queryClient.invalidateQueries({ queryKey: ["schedules"] });
    },
  });

  const replacedEntryIds = new Set(
    schedule.progress_entries.flatMap((entry) => entry.supersedes_entry_id ? [entry.supersedes_entry_id] : []),
  );
  const currentEntries = new Map<string, ScheduleProgress>();
  schedule.progress_entries.forEach((entry) => {
    if (!replacedEntryIds.has(entry.id)) currentEntries.set(entry.activity_id, entry);
  });
  const selectedBaseline = schedule.baselines.find((item) => item.id === baselineId);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const cumulativeQuantity = normalizeDecimal(quantity);
      const cumulativePercent = normalizePercentage(percent);
      setValidationError(null);
      record.mutate({
        activity_id: activityId,
        entry_date: entryDate,
        cumulative_quantity: cumulativeQuantity,
        cumulative_percent: cumulativePercent,
        observation: observation || null,
        supersedes_entry_id: correctionId,
      });
    } catch (error) {
      setValidationError(error instanceof Error ? error : new Error("Revisa los valores de avance."));
    }
  }

  function startCorrection(entry: ScheduleProgress) {
    setActivityId(entry.activity_id);
    setEntryDate(entry.entry_date);
    setQuantity(entry.cumulative_quantity);
    setPercent(entry.cumulative_percent);
    setObservation(entry.observation ?? "");
    setCorrectionId(entry.id);
    setValidationError(null);
  }

  function changeActivity(id: string) {
    setActivityId(id);
    setCorrectionId(null);
    setValidationError(null);
  }

  const activityName = (id: string) => schedule.activities.find((item) => item.id === id)?.name ?? "Actividad";

  return <div className="schedule-stack">
    <form className="editor-panel schedule-form schedule-progress-form" aria-label="Registrar avance" onSubmit={submit}>
      <h2>{correctionId ? "Corregir avance acumulado" : "Registrar avance acumulado"}</h2>
      {correctionId ? <div className="schedule-correction-notice" role="status">Corrigiendo el corte vigente. El registro anterior quedará visible en el historial.</div> : null}
      <label>Actividad<select name="activity_id" required value={activityId} onChange={(event) => changeActivity(event.target.value)}>{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Fecha de corte<input name="entry_date" type="date" value={entryDate} onChange={(event) => setEntryDate(event.target.value)} required /></label>
      <label>Cantidad acumulada<input name="cumulative_quantity" inputMode="decimal" value={quantity} onChange={(event) => setQuantity(event.target.value)} required /></label>
      <label>Porcentaje acumulado<input name="cumulative_percent" inputMode="decimal" value={percent} onChange={(event) => setPercent(event.target.value)} required /></label>
      <label className="span-2">Observación<textarea name="observation" rows={2} value={observation} onChange={(event) => setObservation(event.target.value)} /></label>
      <button className="button primary" disabled={record.isPending}>{correctionId ? "Guardar corrección" : "Registrar avance"}</button>
      {correctionId ? <button type="button" className="button ghost" onClick={() => setCorrectionId(null)} disabled={record.isPending}>Cancelar corrección</button> : null}
      <Feedback error={validationError ?? record.error} />
    </form>

    <section className="editor-panel schedule-baseline-comparison" role="region" aria-label="Comparación con línea base">
      <div>
        <span className="eyebrow">Referencia aprobada</span>
        <h2>Comparar avance</h2>
      </div>
      <label>Línea base para comparar
        <select value={baselineId} onChange={(event) => setBaselineId(event.target.value)} disabled={!schedule.baselines.length}>
          {!schedule.baselines.length ? <option value="">Sin líneas base</option> : null}
          {schedule.baselines.map((item) => <option key={item.id} value={item.id}>{item.name} · versión {item.number}</option>)}
        </select>
      </label>
      {selectedBaseline ? <div className="baseline-comparison-list">
        <strong>{selectedBaseline.name}</strong>
        {selectedBaseline.activities.map((item) => {
          const current = currentEntries.get(item.activity_id);
          return <p key={item.activity_id}>
            <span>{item.activity_name}</span>
            <span>Base: {item.planned_start ?? "sin fecha"} a {item.planned_finish ?? "sin fecha"} · {formatDecimalString(item.planned_quantity)} planificado</span>
            <span>Avance vigente: {current ? `${formatDecimalString(current.cumulative_percent, { minimumFractionDigits: 2 })}%` : "sin corte"}</span>
          </p>;
        })}
      </div> : <p className="schedule-note">Guarda una línea base en Gantt para comparar el avance real.</p>}
    </section>

    <div className="table-panel">
      <div className="table-title"><div><span>Historial inmutable</span><h2>Avance registrado</h2></div><strong>{schedule.progress_entries.length}</strong></div>
      {schedule.progress_entries.length ? <div className="table-scroll"><table><thead><tr><th>Actividad</th><th>Fecha</th><th>Cantidad</th><th>Avance</th><th>Observación</th><th>Acción</th></tr></thead><tbody>
        {schedule.progress_entries.map((entry) => <tr key={entry.id}>
          <td><strong>{activityName(entry.activity_id)}</strong>{entry.supersedes_entry_id ? <span className="schedule-correction-badge">Corrección</span> : null}</td>
          <td>{entry.entry_date}</td>
          <td>{formatDecimalString(entry.cumulative_quantity)}</td>
          <td>{formatDecimalString(entry.cumulative_percent, { minimumFractionDigits: 2 })}%</td>
          <td>{entry.observation ?? "Sin observación"}</td>
          <td>{replacedEntryIds.has(entry.id)
            ? "Reemplazado"
            : currentEntries.get(entry.activity_id)?.id === entry.id
              ? <button type="button" className="text-button inventory-action-button" onClick={() => startCorrection(entry)} aria-label={`Corregir corte ${activityName(entry.activity_id)} del ${entry.entry_date}`}>Corregir</button>
              : "Histórico"}</td>
        </tr>)}
      </tbody></table></div> : <p className="schedule-note">Aún no hay cortes de avance. Registra la primera medición acumulada.</p>}
    </div>
  </div>;
}
