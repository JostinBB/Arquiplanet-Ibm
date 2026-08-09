import { useMemo, useState } from "react";

import { normalizeDecimal, parseIntegerCents, todayIso } from "../../shared/format";
import type { BudgetItem, Schedule } from "../../shared/types";
import { DailyReportSummary, type ActivityDraft, type CostDraft } from "./DailyReportSummary";

const weatherOptions = ["despejado", "nublado", "lluvia", "tormenta", "otro"] as const;

export interface DailyReportPayload {
  project_id: string; schedule_id: string; report_date: string; responsible: string; weather: string;
  working_hours: string; general_notes: string | null; non_working_reason: string | null;
  activities: Array<{ activity_id: string; entry_status: string; quantity_today: string; work_hours: string; crew_size: number; remaining_duration_days: number | null; notes: string | null }>;
  costs: Array<{ activity_id: string; budget_item_id: string; category: string; description: string; quantity: string; unit_cost_cents: number; reference: string | null }>;
}

export function DailyReportForm({ projectId, schedule, budgetItems, initialDate, isSaving, onCancel, onPublish }: {
  projectId: string; schedule: Schedule; budgetItems: BudgetItem[]; isSaving: boolean;
  initialDate?: string;
  onCancel: () => void; onPublish: (payload: DailyReportPayload) => void;
}) {
  const [date, setDate] = useState(initialDate ?? todayIso());
  const [responsible, setResponsible] = useState(() => localStorage.getItem("arquiplanet.execution.responsible") ?? "");
  const [weather, setWeather] = useState<(typeof weatherOptions)[number]>("despejado");
  const [workingHours, setWorkingHours] = useState("8");
  const [generalNotes, setGeneralNotes] = useState("");
  const [nonWorkingReason, setNonWorkingReason] = useState("");
  const [error, setError] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [showCost, setShowCost] = useState(false);
  const [cost, setCost] = useState({ category: "labor" as CostDraft["category"], activityId: schedule.activities[0]?.id ?? "", budgetItemId: budgetItems[0]?.id ?? "", description: "", quantity: "1", unitCost: "" });
  const [activities, setActivities] = useState<ActivityDraft[]>(() => schedule.activities.filter((activity) => activity.activity_type !== "milestone").map((activity) => ({
    activity, selected: !activity.planned_start || !activity.planned_finish || (activity.planned_start <= todayIso() && activity.planned_finish >= todayIso()),
    entryStatus: "worked", quantity: "0", hours: "8", crew: String(activity.crews || 1), remainingDays: activity.duration_days === null ? "" : String(activity.duration_days), notes: "",
  })));
  const proposed = activities.filter((item) => item.selected).length;
  const costDrafts = useMemo<CostDraft[]>(() => {
    if (!showCost || !cost.description.trim() || !cost.activityId || !cost.budgetItemId || !cost.unitCost.trim()) return [];
    try {
      return [{ category: cost.category, activityId: cost.activityId, budgetItemId: cost.budgetItemId, description: cost.description.trim(), quantity: normalizeDecimal(cost.quantity), unitCostCents: parseIntegerCents(cost.unitCost), reference: "" }];
    } catch { return []; }
  }, [cost, showCost]);

  function updateActivity(index: number, patch: Partial<ActivityDraft>) {
    setActivities((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item));
  }

  function review() {
    setError("");
    if (!responsible.trim()) return setError("Escribe quién estuvo a cargo del parte.");
    if (!activities.some((item) => item.selected)) return setError("Selecciona al menos una actividad realizada.");
    try {
      normalizeDecimal(workingHours);
      activities.filter((item) => item.selected).forEach((item) => { normalizeDecimal(item.quantity); normalizeDecimal(item.hours); });
      if (showCost && costDrafts.length === 0) throw new Error("Completa descripción, partida, cantidad y costo en centavos.");
      setReviewing(true);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Revisa los datos del parte."); }
  }

  function publish() {
    try {
      localStorage.setItem("arquiplanet.execution.responsible", responsible.trim());
      onPublish({
        project_id: projectId, schedule_id: schedule.id, report_date: date, responsible: responsible.trim(), weather,
        working_hours: normalizeDecimal(workingHours), general_notes: generalNotes.trim() || null,
        non_working_reason: nonWorkingReason.trim() || null,
        activities: activities.filter((item) => item.selected).map((item) => ({
          activity_id: item.activity.id, entry_status: item.entryStatus, quantity_today: normalizeDecimal(item.quantity),
          work_hours: normalizeDecimal(item.hours), crew_size: Number(item.crew || 0),
          remaining_duration_days: item.remainingDays === "" ? null : Number(item.remainingDays), notes: item.notes.trim() || null,
        })),
        costs: costDrafts.map((item) => ({ activity_id: item.activityId, budget_item_id: item.budgetItemId, category: item.category, description: item.description, quantity: item.quantity, unit_cost_cents: item.unitCostCents, reference: null })),
      });
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Revisa los datos del parte."); }
  }

  if (reviewing) return <div className="daily-form-shell"><DailyReportSummary date={date} responsible={responsible} weather={weather} activities={activities} costs={costDrafts} /><div className="form-actions"><button type="button" className="button ghost" onClick={() => setReviewing(false)} disabled={isSaving}>Volver y editar</button><button type="button" className="button copper" onClick={publish} disabled={isSaving}>{isSaving ? "Publicando…" : "Guardar y publicar"}</button></div>{error ? <div className="feedback error" role="alert">{error}</div> : null}</div>;

  return <form className="daily-form-shell" aria-label="Nuevo parte diario" onSubmit={(event) => { event.preventDefault(); review(); }}>
    <section className="daily-step"><div className="daily-step-number">01</div><div className="daily-step-body"><div className="daily-step-title"><div><span>Datos del día</span><h2>¿Cuándo y quién?</h2></div><small>La obra y el cronograma ya están vinculados.</small></div><div className="execution-grid"><label>Fecha<input type="date" value={date} onChange={(event) => setDate(event.target.value)} required /></label><label>Responsable<input value={responsible} onChange={(event) => setResponsible(event.target.value)} required /></label><label>Clima<select value={weather} onChange={(event) => setWeather(event.target.value as typeof weather)}>{weatherOptions.map((option) => <option key={option}>{option}</option>)}</select></label><label>Horas de jornada<input inputMode="decimal" value={workingHours} onChange={(event) => setWorkingHours(event.target.value)} /></label></div></div></section>
    <section className="daily-step"><div className="daily-step-number">02</div><div className="daily-step-body"><div className="daily-step-title"><div><span>Trabajo ejecutado</span><h2>¿Qué se hizo?</h2></div><strong>{proposed} {proposed === 1 ? "actividad propuesta" : "actividades propuestas"}</strong></div><div className="activity-capture-list">{activities.map((item, index) => <fieldset key={item.activity.id} aria-label={item.activity.name}><label className="activity-check"><input type="checkbox" checked={item.selected} onChange={(event) => updateActivity(index, { selected: event.target.checked })} /><span><strong>{item.activity.name}</strong><small>Plan: {item.activity.planned_start ?? "sin fecha"} → {item.activity.planned_finish ?? "sin fecha"}</small></span></label>{item.selected ? <div className="activity-capture-grid"><label>Estado<select value={item.entryStatus} onChange={(event) => updateActivity(index, { entryStatus: event.target.value as ActivityDraft["entryStatus"] })}><option value="worked">Trabajada</option><option value="started">Iniciada</option><option value="completed">Terminada</option><option value="suspended">Suspendida</option><option value="not_worked">No trabajada</option></select></label><label>Cantidad ejecutada<input inputMode="decimal" value={item.quantity} onChange={(event) => updateActivity(index, { quantity: event.target.value })} /></label><label>Horas trabajadas<input inputMode="decimal" value={item.hours} onChange={(event) => updateActivity(index, { hours: event.target.value })} /></label><label>Personas<input type="number" min="0" value={item.crew} onChange={(event) => updateActivity(index, { crew: event.target.value })} /></label><label>Días restantes<input type="number" min="0" value={item.remainingDays} onChange={(event) => updateActivity(index, { remainingDays: event.target.value })} /></label></div> : null}</fieldset>)}</div></div></section>
    <section className="daily-step"><div className="daily-step-number">03</div><div className="daily-step-body"><div className="daily-step-title"><div><span>Costos no materiales</span><h2>¿Hubo un costo adicional?</h2></div><button type="button" className="text-button" onClick={() => setShowCost((value) => !value)}>{showCost ? "Quitar costo" : "Añadir costo"}</button></div><p className="field-help">Los materiales llegan automáticamente desde Almacén. Aquí registra mano de obra, equipo, transporte, subcontrato o extras.</p>{showCost ? <div className="execution-grid cost-entry"><label>Tipo<select value={cost.category} onChange={(event) => setCost({ ...cost, category: event.target.value as CostDraft["category"] })}><option value="labor">Mano de obra</option><option value="equipment">Equipo</option><option value="transport">Transporte</option><option value="subcontract">Subcontrato</option><option value="extra">Extra</option></select></label><label>Actividad<select value={cost.activityId} onChange={(event) => setCost({ ...cost, activityId: event.target.value })}>{activities.map((item) => <option key={item.activity.id} value={item.activity.id}>{item.activity.name}</option>)}</select></label><label>Partida<select value={cost.budgetItemId} onChange={(event) => setCost({ ...cost, budgetItemId: event.target.value })}>{budgetItems.map((item) => <option key={item.id} value={item.id}>{item.description}</option>)}</select></label><label>Descripción<input value={cost.description} onChange={(event) => setCost({ ...cost, description: event.target.value })} /></label><label>Cantidad<input inputMode="decimal" value={cost.quantity} onChange={(event) => setCost({ ...cost, quantity: event.target.value })} /></label><label>Costo unitario (centavos)<input inputMode="numeric" value={cost.unitCost} onChange={(event) => setCost({ ...cost, unitCost: event.target.value })} /></label></div> : null}</div></section>
    <section className="daily-step"><div className="daily-step-number">04</div><div className="daily-step-body"><div className="daily-step-title"><div><span>Observaciones</span><h2>Lo importante del día</h2></div></div><div className="execution-grid"><label className="span-2">Nota general<textarea rows={3} value={generalNotes} onChange={(event) => setGeneralNotes(event.target.value)} /></label><label className="span-2">Motivo si trabajaron fuera del calendario <span className="optional-label">Solo cuando corresponda</span><input value={nonWorkingReason} onChange={(event) => setNonWorkingReason(event.target.value)} /></label></div></div></section>
    {error ? <div className="feedback error" role="alert">{error}</div> : null}<div className="form-actions"><button type="button" className="button ghost" onClick={onCancel}>Cancelar</button><button type="submit" className="button primary">Revisar parte</button></div>
  </form>;
}
