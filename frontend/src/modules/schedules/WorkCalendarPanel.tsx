import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../shared/api";
import { Feedback } from "../../shared/components/Feedback";
import { normalizeDecimal } from "../../shared/format";
import type { WorkCalendar } from "../../shared/types";

const weekdayNames = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

export function CreateWorkCalendarForm({ projectId, onCreated }: { projectId: string; onCreated: (calendar: WorkCalendar) => void }) {
  const queryClient = useQueryClient();
  const [workingDays, setWorkingDays] = useState([0, 1, 2, 3, 4]);
  const [validationError, setValidationError] = useState<Error | null>(null);
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<WorkCalendar>("/work-calendars", body),
    onSuccess: (created) => {
      queryClient.setQueryData<WorkCalendar[]>(["work-calendars"], (current = []) => [...current.filter((item) => item.id !== created.id), created]);
      onCreated(created);
    },
  });

  function toggleWeekday(weekday: number) {
    setWorkingDays((current) => current.includes(weekday)
      ? current.filter((item) => item !== weekday)
      : [...current, weekday].sort((left, right) => left - right));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      if (!workingDays.length) throw new Error("Selecciona al menos un día laborable.");
      setValidationError(null);
      create.mutate({
        project_id: projectId,
        name: data.get("name"),
        hours_per_day: normalizeDecimal(String(data.get("hours_per_day") ?? "")),
        timezone: data.get("timezone"),
        working_weekdays: workingDays,
        is_default: true,
      });
    } catch (error) {
      setValidationError(error instanceof Error ? error : new Error("Revisa la configuración del calendario."));
    }
  }

  return <form className="editor-panel schedule-form schedule-create-calendar" aria-label="Crear calendario laboral" onSubmit={submit}>
    <h3>Primer calendario de la obra</h3>
    <p className="schedule-note">Define la jornada antes de generar fechas. Podrás ajustarla y añadir feriados después.</p>
    <label>Nombre del calendario<input name="name" required defaultValue="Jornada de obra" /></label>
    <label>Horas por día<input name="hours_per_day" inputMode="decimal" required defaultValue="8.000000" /></label>
    <label>Zona horaria<input name="timezone" required defaultValue="America/Guayaquil" /></label>
    <fieldset className="schedule-weekdays"><legend>Días laborables</legend>{weekdayNames.map((name, weekday) => <label key={name}><input type="checkbox" checked={workingDays.includes(weekday)} onChange={() => toggleWeekday(weekday)} />{name}</label>)}</fieldset>
    <button className="button primary" disabled={create.isPending}>Crear calendario</button>
    <Feedback error={validationError ?? create.error} />
  </form>;
}

export function WorkCalendarPanel({ calendar }: { calendar: WorkCalendar }) {
  const queryClient = useQueryClient();
  const [workingDays, setWorkingDays] = useState(() => calendar.weekdays.filter((day) => day.is_working).map((day) => day.weekday));
  const [isDefault, setIsDefault] = useState(calendar.is_default);
  const [validationError, setValidationError] = useState<Error | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["work-calendars"] });

  const update = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch<WorkCalendar>(`/work-calendars/${calendar.id}`, body),
    onSuccess: refresh,
  });
  const addException = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post(`/work-calendars/${calendar.id}/exceptions`, body),
    onSuccess: refresh,
  });

  function toggleWeekday(weekday: number) {
    setWorkingDays((current) => current.includes(weekday)
      ? current.filter((item) => item !== weekday)
      : [...current, weekday].sort((left, right) => left - right));
  }

  function saveCalendar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      const hoursPerDay = normalizeDecimal(String(data.get("hours_per_day") ?? ""));
      if (!workingDays.length) throw new Error("Selecciona al menos un día laborable.");
      setValidationError(null);
      update.mutate({
        row_version: calendar.row_version,
        name: data.get("name"),
        hours_per_day: hoursPerDay,
        timezone: data.get("timezone"),
        working_weekdays: workingDays,
        is_default: isDefault,
      });
    } catch (error) {
      setValidationError(error instanceof Error ? error : new Error("Revisa la configuración del calendario."));
    }
  }

  function submitException(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    addException.mutate({
      exception_date: data.get("exception_date"),
      is_working: data.get("is_working") === "true",
      description: data.get("description"),
    });
  }

  return <div className="schedule-calendar-editor">
    <form className="schedule-form" aria-label="Editar calendario laboral" onSubmit={saveCalendar}>
      <h3>{calendar.name}</h3>
      <label>Nombre del calendario<input name="name" required defaultValue={calendar.name} /></label>
      <label>Horas por día<input name="hours_per_day" inputMode="decimal" required defaultValue={calendar.hours_per_day} /></label>
      <label>Zona horaria<input name="timezone" required defaultValue={calendar.timezone} /></label>
      <fieldset className="schedule-weekdays">
        <legend>Días laborables</legend>
        {weekdayNames.map((name, weekday) => <label key={name}><input type="checkbox" checked={workingDays.includes(weekday)} onChange={() => toggleWeekday(weekday)} />{name}</label>)}
      </fieldset>
      <label className="schedule-default-calendar"><input type="checkbox" checked={isDefault} onChange={(event) => setIsDefault(event.target.checked)} />Usar por defecto en esta obra</label>
      <button className="button primary" disabled={update.isPending}>Guardar calendario</button>
      <Feedback error={validationError ?? update.error} />
    </form>

    <form className="schedule-form" aria-label="Añadir excepción laboral" onSubmit={submitException}>
      <h3>Excepción de jornada</h3>
      <label>Fecha de excepción<input name="exception_date" type="date" required /></label>
      <label>Ese día será<select name="is_working" defaultValue="false"><option value="false">No laborable</option><option value="true">Laborable</option></select></label>
      <label>Motivo<input name="description" required placeholder="Feriado, jornada extraordinaria…" /></label>
      <button className="button primary" disabled={addException.isPending}>Añadir excepción</button>
      <Feedback error={addException.error} />
      {calendar.exceptions.length ? <ul className="schedule-exceptions">{calendar.exceptions.map((item) => <li key={item.id}><strong>{item.exception_date}</strong><span>{item.description}</span><small>{item.is_working ? "Se trabaja" : "No se trabaja"}</small></li>)}</ul> : <p className="schedule-note">No hay feriados ni jornadas extraordinarias registrados.</p>}
    </form>
  </div>;
}
