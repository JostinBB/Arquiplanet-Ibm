import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../shared/api";
import { PageHeader } from "../../shared/components/PageHeader";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { todayIso } from "../../shared/format";
import type { Budget, Schedule, WorkCalendar } from "../../shared/types";
import { GanttPanel } from "./GanttPanel";
import { ProgressPanel } from "./ProgressPanel";
import { LastPlannerPanel } from "./LastPlannerPanel";
import { CreateWorkCalendarForm, WorkCalendarPanel } from "./WorkCalendarPanel";
import { ScheduleCalendar } from "./ScheduleCalendar";

type View = "calendar" | "gantt" | "progress" | "weekly";

export function SchedulesPage() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>("gantt");
  const [budgetId, setBudgetId] = useState("");
  const [calendarId, setCalendarId] = useState("");
  const [selectedItems, setSelectedItems] = useState<string[]>([]);
  const [chosenScheduleId, setChosenScheduleId] = useState("");

  const budgets = useQuery({ queryKey: ["budgets"], queryFn: () => api.get<Budget[]>("/budgets") });
  const calendars = useQuery({ queryKey: ["work-calendars"], queryFn: () => api.get<WorkCalendar[]>("/work-calendars") });
  const schedules = useQuery({ queryKey: ["schedules"], queryFn: () => api.get<Schedule[]>("/schedules") });
  const generate = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<Schedule>("/schedules/from-budget", body),
    onSuccess: async (created) => {
      setChosenScheduleId(created.id);
      await queryClient.invalidateQueries({ queryKey: ["schedules"] });
    },
  });

  const published = budgets.data?.filter((item) => item.status === "published") ?? [];
  const budget = published.find((item) => item.id === budgetId);
  const items = budget?.sections.flatMap((section) => section.items) ?? [];
  const projectCalendars = calendars.data?.filter((item) => item.project_id === budget?.project_id && !item.archived_at) ?? [];
  const fallbackCalendar = projectCalendars.find((item) => item.is_default) ?? projectCalendars.find(() => true);
  const effectiveCalendarId = projectCalendars.some((item) => item.id === calendarId) ? calendarId : fallbackCalendar?.id ?? "";
  const selectedCalendar = projectCalendars.find((item) => item.id === effectiveCalendarId);
  const selectedSchedule = schedules.data?.find((item) => item.id === chosenScheduleId) ?? schedules.data?.find(() => true);

  function toggle(id: string) {
    setSelectedItems((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  }

  function chooseBudget(id: string) {
    setBudgetId(id);
    setCalendarId("");
    setSelectedItems([]);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!budget || !selectedItems.length || !effectiveCalendarId) return;
    const data = new FormData(event.currentTarget);
    generate.mutate({
      budget_id: budget.id,
      budget_item_ids: selectedItems,
      name: String(data.get("name")),
      start_date: data.get("start_date"),
      work_calendar_id: effectiveCalendarId,
    });
  }

  return <section className="page-stack schedules-page">
    <PageHeader index="06" title="Cronograma" description="Programa la obra, registra avance y protege los compromisos de las próximas seis semanas." />

    {budgets.error ? <div className="inventory-query-error" role="alert"><span>No se pudieron cargar los presupuestos publicados. Reintenta para generar un cronograma.</span><button type="button" className="button ghost" onClick={() => void budgets.refetch()} disabled={budgets.isFetching}>Reintentar presupuestos</button></div> : null}
    {calendars.error ? <div className="inventory-query-error" role="alert"><span>No se pudieron cargar los calendarios laborales. Reintenta antes de generar el cronograma.</span><button type="button" className="button ghost" onClick={() => void calendars.refetch()} disabled={calendars.isFetching}>Reintentar calendarios</button></div> : null}

    <form className="editor-panel schedule-generator" onSubmit={submit} aria-label="Generar cronograma">
      <div className="schedule-generator-fields">
        <label>Presupuesto publicado<select value={budgetId} onChange={(event) => chooseBudget(event.target.value)}><option value="">Selecciona un presupuesto</option>{published.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}</select></label>
        <label>Calendario laboral<select value={effectiveCalendarId} onChange={(event) => setCalendarId(event.target.value)} disabled={!budget || calendars.isLoading}><option value="">{budget ? "Selecciona un calendario" : "Primero selecciona una obra"}</option>{projectCalendars.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}{entry.is_default ? " · predeterminado" : ""}</option>)}</select></label>
        <label>Nombre del cronograma<input name="name" required defaultValue={budget ? `Cronograma ${budget.name}` : "Cronograma de obra"} key={budgetId} /></label>
        <label>Fecha de inicio<input name="start_date" type="date" required defaultValue={todayIso()} /></label>
      </div>
      <fieldset className="schedule-items"><legend>Partidas para programar</legend>{items.length ? items.map((item) => <label key={item.id}><input type="checkbox" checked={selectedItems.includes(item.id)} onChange={() => toggle(item.id)} />{item.description}</label>) : <span>Selecciona un presupuesto publicado para elegir sus partidas.</span>}</fieldset>
      <div className="form-actions"><button className="button primary" disabled={!budgetId || !effectiveCalendarId || !selectedItems.length || generate.isPending}>Generar cronograma</button>{generate.error && generate.variables ? <button type="button" className="button ghost" onClick={() => generate.mutate(generate.variables)} disabled={generate.isPending}>Reintentar generación</button> : null}</div>
      <Feedback error={generate.error} />
    </form>

    {selectedCalendar ? <details className="editor-panel schedule-calendar-details">
      <summary>Configurar calendario laboral</summary>
      <p>Define la jornada real de esta obra y registra feriados o días extraordinarios.</p>
      <WorkCalendarPanel key={`${selectedCalendar.id}-${selectedCalendar.row_version}`} calendar={selectedCalendar} />
    </details> : budget && !calendars.error && !calendars.isLoading ? <CreateWorkCalendarForm projectId={budget.project_id} onCreated={(created) => setCalendarId(created.id)} /> : null}

    <div className="schedule-context"><label>Cronograma activo<select value={selectedSchedule?.id ?? ""} onChange={(event) => setChosenScheduleId(event.target.value)} disabled={!schedules.data?.length}><option value="">Sin cronogramas</option>{schedules.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>{selectedSchedule ? <span>Inicio contractual: {selectedSchedule.start_date}</span> : null}</div>
    {schedules.error ? <div className="inventory-query-error" role="alert"><span>No se pudieron cargar los cronogramas. Reintenta para continuar la planificación.</span><button type="button" className="button ghost" onClick={() => void schedules.refetch()} disabled={schedules.isFetching}>Reintentar cronogramas</button></div> : null}
    <div className="inventory-tabs" role="group" aria-label="Vistas de cronograma">{([['calendar','Calendario'], ['gantt','Gantt'], ['progress','Avance'], ['weekly','Plan de 6 semanas']] as const).map(([id, label]) => <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}</div>
    {schedules.isLoading ? <LoadingBlock /> : selectedSchedule ? view === "calendar" ? <ScheduleCalendar key={selectedSchedule.id} schedule={selectedSchedule} /> : view === "gantt" ? <GanttPanel key={selectedSchedule.id} schedule={selectedSchedule} /> : view === "progress" ? <ProgressPanel key={selectedSchedule.id} schedule={selectedSchedule} /> : <LastPlannerPanel key={selectedSchedule.id} schedule={selectedSchedule} /> : !schedules.error ? <div className="empty-rows">No hay cronogramas. Selecciona un presupuesto publicado y sus partidas para generar el primero.</div> : null}
  </section>;
}
