import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SchedulesPage } from "../src/modules/schedules/SchedulesPage";
import { ApiError, api } from "../src/shared/api";
import type { Schedule, SchedulePpc, WorkCalendar } from "../src/shared/types";

const budget = { id: "budget-1", display_number: 4, project_id: "project-1", name: "Casa Río", status: "published", sections: [{ id: "section-1", budget_id: "budget-1", parent_id: null, code: "01", name: "Obra", classification: null, sort_order: 0, items: [{ id: "item-1", section_id: "section-1", code: "IT-01", description: "Excavación manual", quantity: "10.000000", unit_id: "unit-1", apu_version_id: "apu-1", unit_price_cents: 100, subtotal_cents: 1000, sort_order: 0 }] }], adjustments: [] };
const calendar: WorkCalendar = {
  id: "calendar-1", project_id: "project-1", name: "Jornada de obra", hours_per_day: "8.000000",
  timezone: "America/Guayaquil", is_default: true, row_version: 1, archived_at: null,
  weekdays: [0, 1, 2, 3, 4, 5, 6].map((weekday) => ({ weekday, is_working: weekday < 5 })),
  exceptions: [{ id: "exception-1", exception_date: "2026-08-10", is_working: false, description: "Feriado local" }],
};
const schedule: Schedule = {
  id: "schedule-1", budget_id: "budget-1", project_id: "project-1", work_calendar_id: "calendar-1", name: "Casa Río — obra", start_date: "2026-08-10", status: "draft", row_version: 1, archived_at: null,
  activities: [
    { id: "activity-1", schedule_id: "schedule-1", parent_id: null, name: "Excavación manual", activity_type: "activity", planned_start: null, planned_finish: null, duration_days: null, planned_quantity: "10.000000", daily_productivity: null, crews: 1, duration_source: "missing", early_start: null, early_finish: null, late_start: null, late_finish: null, total_float_days: null, is_critical: false, status: "draft", sort_order: 0, row_version: 1 },
    { id: "activity-2", schedule_id: "schedule-1", parent_id: null, name: "Cimentación", activity_type: "activity", planned_start: "2026-08-12", planned_finish: "2026-08-14", duration_days: 3, planned_quantity: "6.000000", daily_productivity: "2.000000", crews: 1, duration_source: "productivity", early_start: null, early_finish: null, late_start: null, late_finish: null, total_float_days: 0, is_critical: true, status: "draft", sort_order: 1, row_version: 2 },
  ],
  activity_budget_items: [], dependencies: [{ id: "dependency-1", predecessor_id: "activity-1", successor_id: "activity-2", dependency_type: "FS", lag_days: 0 }],
  baselines: [{ id: "baseline-1", schedule_id: "schedule-1", number: 1, name: "Contrato", reason: "Aprobado", created_at: "2026-08-10T12:00:00Z", activities: [{ activity_id: "activity-2", activity_name: "Cimentación", planned_start: "2026-08-12", planned_finish: "2026-08-14", duration_days: 3, planned_quantity: "6.000000" }] }], progress_entries: [{ id: "progress-1", activity_id: "activity-2", entry_date: "2026-08-13", cumulative_quantity: "2.000000", cumulative_percent: "33.33", observation: "Primer corte", supersedes_entry_id: null, created_at: "2026-08-13T12:00:00Z" }],
  constraints: [{ id: "constraint-1", activity_id: "activity-1", constraint_type: "materiales", description: "Confirmar acero", responsible: "Fiscalización", required_by: "2026-08-10", status: "open", released_on: null }],
  weekly_plans: [{ id: "plan-1", schedule_id: "schedule-1", week_start: "2026-08-10", window_end: "2026-09-20", status: "draft", notes: null, locked_at: null, commitments: [{ id: "commitment-1", weekly_plan_id: "plan-1", activity_id: "activity-1", committed_quantity: "3.000000", status: "planned", failure_reason: null, notes: null }] }, { id: "plan-2", schedule_id: "schedule-1", week_start: "2026-08-17", window_end: "2026-09-27", status: "draft", notes: "Segundo frente", locked_at: null, commitments: [{ id: "commitment-2", weekly_plan_id: "plan-2", activity_id: "activity-2", committed_quantity: "1.500000", status: "planned", failure_reason: null, notes: null }] }],
};

function renderSchedules(options: { schedules?: Schedule[]; scheduleError?: Error; calendars?: WorkCalendar[]; calendarError?: Error; ppcError?: Error; ppcPromise?: Promise<SchedulePpc[]> } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const get = vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/budgets") return Promise.resolve([budget]);
    if (path === "/work-calendars") return options.calendarError ? Promise.reject(options.calendarError) : Promise.resolve(options.calendars ?? [calendar]);
    if (path === "/schedules") return options.scheduleError ? Promise.reject(options.scheduleError) : Promise.resolve(options.schedules ?? [schedule]);
    if (path === "/schedules/schedule-1/ppc") return options.ppcPromise ?? (options.ppcError ? Promise.reject(options.ppcError) : Promise.resolve([{ weekly_plan_id: "plan-1", week_start: "2026-08-10", completed: 3, not_completed: 1, ppc_percent: "75.00" }, { weekly_plan_id: "plan-2", week_start: "2026-08-17", completed: 0, not_completed: 0, ppc_percent: null }]));
    return Promise.resolve([]);
  });
  return { ...render(<QueryClientProvider client={queryClient}><SchedulesPage /></QueryClientProvider>), get };
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("cronograma", () => {
  it("genera actividades solo de partidas seleccionadas", async () => {
    const user = userEvent.setup(); const post = vi.spyOn(api, "post").mockResolvedValue(schedule); renderSchedules({ schedules: [] });
    await screen.findByRole("option", { name: "Casa Río" });
    await user.selectOptions(screen.getByLabelText("Presupuesto publicado"), "budget-1");
    await user.click(screen.getByRole("checkbox", { name: "Excavación manual" }));
    await user.click(screen.getByRole("button", { name: "Generar cronograma" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/schedules/from-budget", expect.objectContaining({ budget_id: "budget-1", budget_item_ids: ["item-1"], work_calendar_id: "calendar-1" })));
  });

  it("configura días y excepciones del calendario laboral con las rutas reales", async () => {
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patch").mockResolvedValue(calendar);
    const post = vi.spyOn(api, "post").mockResolvedValue(calendar.exceptions[0]);
    renderSchedules({ schedules: [] });
    await screen.findByRole("option", { name: "Casa Río" });
    await user.selectOptions(screen.getByLabelText("Presupuesto publicado"), "budget-1");
    expect(screen.getByLabelText("Calendario laboral")).toHaveValue("calendar-1");
    await user.click(screen.getByText("Configurar calendario laboral"));
    await user.click(screen.getByRole("checkbox", { name: "Sábado" }));
    await user.click(screen.getByRole("button", { name: "Guardar calendario" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/work-calendars/calendar-1", {
      row_version: 1, name: "Jornada de obra", hours_per_day: "8.000000",
      timezone: "America/Guayaquil", working_weekdays: [0, 1, 2, 3, 4, 5], is_default: true,
    }));

    const exceptionForm = screen.getByRole("form", { name: "Añadir excepción laboral" });
    await user.type(within(exceptionForm).getByLabelText("Fecha de excepción"), "2026-11-03");
    await user.selectOptions(within(exceptionForm).getByLabelText("Ese día será"), "false");
    await user.type(within(exceptionForm).getByLabelText("Motivo"), "Independencia de Cuenca");
    await user.click(within(exceptionForm).getByRole("button", { name: "Añadir excepción" }));
    expect(post).toHaveBeenCalledWith("/work-calendars/calendar-1/exceptions", {
      exception_date: "2026-11-03", is_working: false, description: "Independencia de Cuenca",
    });
    expect(screen.getByText("Feriado local")).toBeInTheDocument();
  });

  it("explica el error de calendarios y permite reintentarlo", async () => {
    const user = userEvent.setup();
    const { get } = renderSchedules({ schedules: [], calendarError: new ApiError("Sin calendarios", 503) });
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar los calendarios laborales");
    await user.click(screen.getByRole("button", { name: "Reintentar calendarios" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/work-calendars")).toHaveLength(2));
  });

  it("crea el primer calendario laboral de una obra", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(calendar);
    renderSchedules({ schedules: [], calendars: [] });
    await screen.findByRole("option", { name: "Casa Río" });
    await user.selectOptions(screen.getByLabelText("Presupuesto publicado"), "budget-1");
    const form = screen.getByRole("form", { name: "Crear calendario laboral" });
    await user.clear(within(form).getByLabelText("Nombre del calendario"));
    await user.type(within(form).getByLabelText("Nombre del calendario"), "Jornada estructura");
    await user.click(within(form).getByRole("button", { name: "Crear calendario" }));
    expect(post).toHaveBeenCalledWith("/work-calendars", {
      project_id: "project-1", name: "Jornada estructura", hours_per_day: "8.000000",
      timezone: "America/Guayaquil", working_weekdays: [0, 1, 2, 3, 4], is_default: true,
    });
  });

  it("muestra todas las actividades y edita duración, dependencias, recálculo y línea base", async () => {
    const user = userEvent.setup(); const patch = vi.spyOn(api, "patch").mockResolvedValue(schedule.activities[0]); const post = vi.spyOn(api, "post").mockResolvedValue(schedule); const remove = vi.spyOn(api, "delete").mockResolvedValue(); renderSchedules();
    expect((await screen.findAllByText("Excavación manual")).length).toBeGreaterThan(1); expect(screen.getAllByText("Cimentación").length).toBeGreaterThan(1); expect(screen.getByText("Falta duración")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Actividad para editar"), "activity-1"); expect(screen.getByLabelText("Duración manual")).toHaveAttribute("min", "1"); await user.clear(screen.getByLabelText("Duración manual")); await user.type(screen.getByLabelText("Duración manual"), "4"); await user.click(screen.getByRole("button", { name: "Guardar duración" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/schedules/schedule-1/activities/activity-1", { row_version: 1, duration_days: 4, daily_productivity: null }));
    await user.click(screen.getByText("Opciones avanzadas del Gantt"));
    await user.selectOptions(screen.getByLabelText("Predecesora"), "activity-1"); await user.selectOptions(screen.getByLabelText("Sucesora"), "activity-2"); await user.selectOptions(screen.getByLabelText("Tipo de dependencia"), "SS"); await user.clear(screen.getByLabelText("Desfase en días laborables")); await user.type(screen.getByLabelText("Desfase en días laborables"), "2"); await user.click(screen.getByRole("button", { name: "Añadir dependencia" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/schedules/schedule-1/dependencies", { predecessor_id: "activity-1", successor_id: "activity-2", dependency_type: "SS", lag_days: 2 }));
    await user.click(screen.getByRole("button", { name: "Eliminar dependencia Excavación manual a Cimentación" })); expect(remove).toHaveBeenCalledWith("/schedules/schedule-1/dependencies/dependency-1");
    await user.click(screen.getByRole("button", { name: "Recalcular fechas" })); expect(post).toHaveBeenCalledWith("/schedules/schedule-1/recalculate");
    await user.type(screen.getByLabelText("Nombre de línea base"), "Contrato"); await user.type(screen.getByLabelText("Motivo de línea base"), "Aprobada"); await user.click(screen.getByRole("button", { name: "Guardar línea base" })); expect(post).toHaveBeenCalledWith("/schedules/schedule-1/baselines", { name: "Contrato", reason: "Aprobada" });
  });

  it("dibuja una línea temporal accesible, consulta baseline y crea un hito jerárquico", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(schedule.activities[1]);
    renderSchedules();
    const timeline = await screen.findByRole("region", { name: "Línea temporal Gantt" });
    expect(within(timeline).getByRole("img", { name: "Cimentación: 2026-08-12 a 2026-08-14" })).toBeInTheDocument();
    expect(screen.getByLabelText("Línea base visible")).toHaveValue("baseline-1");
    expect(within(timeline).getByRole("img", { name: "Línea base Contrato para Cimentación: 2026-08-12 a 2026-08-14" })).toBeInTheDocument();

    await user.click(screen.getByText("Opciones avanzadas del Gantt"));
    const form = screen.getByRole("form", { name: "Crear actividad o hito" });
    await user.type(within(form).getByLabelText("Nombre de actividad"), "Inicio de estructura");
    await user.selectOptions(within(form).getByLabelText("Tipo de elemento"), "milestone");
    await user.selectOptions(within(form).getByLabelText("Actividad superior"), "activity-1");
    await user.click(within(form).getByRole("button", { name: "Crear hito" }));
    expect(post).toHaveBeenCalledWith("/schedules/schedule-1/activities", {
      name: "Inicio de estructura", parent_id: "activity-1", activity_type: "milestone",
      planned_quantity: null, daily_productivity: null, crews: 1, duration_days: 0, sort_order: 2,
    });
  });

  it("conserva el modo por rendimiento de una actividad existente", async () => {
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patch").mockResolvedValue(schedule.activities[1]);
    renderSchedules();
    await screen.findByText("Falta duración");
    await user.selectOptions(screen.getByLabelText("Actividad para editar"), "activity-2");
    expect(screen.getByLabelText("Modo de duración")).toHaveValue("productivity");
    expect(screen.queryByLabelText("Duración manual")).not.toBeInTheDocument();
    const productivity = screen.getByLabelText("Rendimiento diario");
    expect(productivity).toHaveValue("2.000000");
    await user.clear(productivity);
    await user.type(productivity, "2,5");
    await user.clear(screen.getByLabelText("Cuadrillas"));
    await user.type(screen.getByLabelText("Cuadrillas"), "2");
    await user.click(screen.getByRole("button", { name: "Guardar duración" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/schedules/schedule-1/activities/activity-2", {
      row_version: 2, duration_days: null, daily_productivity: "2.5", crews: 2,
    }));
  });

  it("explica un rendimiento decimal inválido sin convertir la duración", async () => {
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patch").mockResolvedValue(schedule.activities[1]);
    renderSchedules();
    await screen.findByText("Falta duración");
    await user.selectOptions(screen.getByLabelText("Actividad para editar"), "activity-2");
    await user.clear(screen.getByLabelText("Rendimiento diario"));
    await user.type(screen.getByLabelText("Rendimiento diario"), "2,5,1");
    await user.click(screen.getByRole("button", { name: "Guardar duración" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("hasta 6 decimales");
    expect(patch).not.toHaveBeenCalled();
  });

  it("registra avance decimal y muestra su historial", async () => {
    const user = userEvent.setup(); const post = vi.spyOn(api, "post").mockResolvedValue(schedule.progress_entries[0]); renderSchedules(); await user.click(await screen.findByRole("button", { name: "Avance" }));
    const form = screen.getByRole("form", { name: "Registrar avance" }); await user.selectOptions(within(form).getByLabelText("Actividad"), "activity-1"); await user.type(within(form).getByLabelText("Cantidad acumulada"), "2,5"); await user.type(within(form).getByLabelText("Porcentaje acumulado"), "25,50"); await user.click(within(form).getByRole("button", { name: "Registrar avance" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/schedules/schedule-1/progress", expect.objectContaining({ activity_id: "activity-1", cumulative_quantity: "2.5", cumulative_percent: "25.50" })));
    expect(screen.getByText("Primer corte")).toBeInTheDocument();
  });

  it("corrige el corte vigente y lo compara con la línea base elegida", async () => {
    const correctedSchedule: Schedule = {
      ...schedule,
      progress_entries: [...schedule.progress_entries, {
        id: "progress-2", activity_id: "activity-2", entry_date: "2026-08-14",
        cumulative_quantity: "2.500000", cumulative_percent: "41.67",
        observation: "Ajuste de fiscalización", supersedes_entry_id: "progress-1",
        created_at: "2026-08-14T12:00:00Z",
      }],
    };
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(correctedSchedule.progress_entries[1]);
    renderSchedules({ schedules: [correctedSchedule] });
    await user.click(await screen.findByRole("button", { name: "Avance" }));

    expect(screen.getByText("Corrección")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Línea base para comparar"), "baseline-1");
    expect(screen.getByRole("region", { name: "Comparación con línea base" })).toHaveTextContent("Contrato");
    expect(screen.getByRole("region", { name: "Comparación con línea base" })).toHaveTextContent("6");

    await user.click(screen.getByRole("button", { name: "Corregir corte Cimentación del 2026-08-14" }));
    expect(screen.getByRole("status")).toHaveTextContent("Corrigiendo el corte vigente");
    const form = screen.getByRole("form", { name: "Registrar avance" });
    await user.clear(within(form).getByLabelText("Cantidad acumulada"));
    await user.type(within(form).getByLabelText("Cantidad acumulada"), "2,75");
    await user.clear(within(form).getByLabelText("Porcentaje acumulado"));
    await user.type(within(form).getByLabelText("Porcentaje acumulado"), "45,83");
    await user.click(within(form).getByRole("button", { name: "Guardar corrección" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/schedules/schedule-1/progress", expect.objectContaining({
      activity_id: "activity-2", cumulative_quantity: "2.75", cumulative_percent: "45.83",
      supersedes_entry_id: "progress-2",
    })));
  });

  it("distingue cortes históricos de la entrada reemplazada por una corrección", async () => {
    const progressSchedule: Schedule = {
      ...schedule,
      progress_entries: [
        { id: "progress-1", activity_id: "activity-2", entry_date: "2026-08-12", cumulative_quantity: "1.000000", cumulative_percent: "20.00", observation: "Primer corte ordinario", supersedes_entry_id: null, created_at: "2026-08-12T12:00:00Z" },
        { id: "progress-2", activity_id: "activity-2", entry_date: "2026-08-13", cumulative_quantity: "2.000000", cumulative_percent: "40.00", observation: "Segundo corte ordinario", supersedes_entry_id: null, created_at: "2026-08-13T12:00:00Z" },
        { id: "progress-3", activity_id: "activity-2", entry_date: "2026-08-13", cumulative_quantity: "2.250000", cumulative_percent: "45.00", observation: "Corrección del segundo corte", supersedes_entry_id: "progress-2", created_at: "2026-08-13T13:00:00Z" },
      ],
    };
    const user = userEvent.setup();
    renderSchedules({ schedules: [progressSchedule] });
    await user.click(await screen.findByRole("button", { name: "Avance" }));

    const historicalRow = screen.getByText("Primer corte ordinario").closest("tr");
    const replacedRow = screen.getByText("Segundo corte ordinario").closest("tr");
    const currentRow = screen.getByText("Corrección del segundo corte").closest("tr");
    expect(historicalRow).not.toBeNull();
    expect(replacedRow).not.toBeNull();
    expect(currentRow).not.toBeNull();
    expect(within(historicalRow!).getByText("Histórico")).toBeInTheDocument();
    expect(within(historicalRow!).queryByText("Reemplazado")).not.toBeInTheDocument();
    expect(within(replacedRow!).getByText("Reemplazado")).toBeInTheDocument();
    expect(within(currentRow!).getByRole("button", { name: "Corregir corte Cimentación del 2026-08-13" })).toBeInTheDocument();
  });

  it("explica un decimal inválido sin enviar el avance", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({});
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Avance" }));
    const form = screen.getByRole("form", { name: "Registrar avance" });
    await user.type(within(form).getByLabelText("Cantidad acumulada"), "1");
    await user.type(within(form).getByLabelText("Porcentaje acumulado"), "10,123");
    await user.click(within(form).getByRole("button", { name: "Registrar avance" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent("máximo 2 decimales");
    expect(post.mock.calls.some(([path]) => path === "/schedules/schedule-1/progress")).toBe(false);
  });

  it("gestiona restricciones, compromisos, bloqueo, incumplimiento y PPC", async () => {
    const user = userEvent.setup(); vi.spyOn(window, "confirm").mockReturnValue(true); const post = vi.spyOn(api, "post").mockResolvedValue({}); const patch = vi.spyOn(api, "patch").mockResolvedValue({}); renderSchedules(); await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    expect(await screen.findByText("PPC 75,00%")).toBeInTheDocument();
    const constraintForm = screen.getByRole("form", { name: "Crear restricción" }); await user.selectOptions(within(constraintForm).getByLabelText("Actividad"), "activity-2"); await user.type(within(constraintForm).getByLabelText("Tipo"), "informacion"); await user.type(within(constraintForm).getByLabelText("Descripción"), "Planos aprobados"); await user.type(within(constraintForm).getByLabelText("Responsable"), "Dirección"); await user.type(within(constraintForm).getByLabelText("Fecha requerida"), "2026-08-15"); await user.click(within(constraintForm).getByRole("button", { name: "Crear restricción" }));
    expect(post).toHaveBeenCalledWith("/schedules/schedule-1/constraints", { activity_id: "activity-2", constraint_type: "informacion", description: "Planos aprobados", responsible: "Dirección", required_by: "2026-08-15" });
    await user.click(screen.getByRole("button", { name: "Liberar Confirmar acero" })); expect(patch).toHaveBeenCalledWith("/schedules/schedule-1/constraints/constraint-1", expect.objectContaining({ status: "released" }));
    await user.type(screen.getByLabelText("Inicio del plan (lunes)"), "2026-08-17"); await user.click(screen.getByRole("button", { name: "Crear plan de 6 semanas" })); expect(post).toHaveBeenCalledWith("/schedules/schedule-1/weekly-plans", { week_start: "2026-08-17", notes: null });
    await user.selectOptions(screen.getByLabelText("Actividad comprometida"), "activity-2"); await user.type(screen.getByLabelText("Cantidad comprometida"), "2,5"); await user.click(screen.getByRole("button", { name: "Añadir compromiso" })); expect(post).toHaveBeenCalledWith("/schedules/schedule-1/weekly-plans/plan-1/commitments", { activity_id: "activity-2", committed_quantity: "2.5", notes: null });
    await user.click(screen.getByRole("button", { name: "Bloquear plan" })); expect(post).toHaveBeenCalledWith("/schedules/schedule-1/weekly-plans/plan-1/lock");
    await user.selectOptions(screen.getByLabelText("Causa de incumplimiento para Excavación manual"), "materiales"); await user.click(screen.getByRole("button", { name: "Marcar no cumplido Excavación manual" })); expect(patch).toHaveBeenCalledWith("/schedules/schedule-1/commitments/commitment-1", { status: "not_completed", failure_reason: "materiales", notes: null });
  });

  it("selecciona entre varios planes y muestra PPC y compromisos del elegido", async () => {
    const user = userEvent.setup(); const remove = vi.spyOn(api, "delete").mockResolvedValue(); renderSchedules(); await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" })); const planSelect = await screen.findByLabelText("Plan semanal activo"); expect(within(planSelect).getAllByRole("option")).toHaveLength(2); await user.selectOptions(planSelect, "plan-2"); const withdraw = screen.getByRole("button", { name: "Retirar compromiso Cimentación" }); expect(withdraw).toBeInTheDocument(); expect(screen.getByText("PPC sin cierre")).toBeInTheDocument(); expect(screen.getByRole("region", { name: "Historial PPC" })).toHaveTextContent("75,00%"); await user.click(withdraw); expect(remove).toHaveBeenCalledWith("/schedules/schedule-1/commitments/commitment-2");
  });

  it("auto-selecciona el plan semanal devuelto al crearlo", async () => {
    const createdPlan = { id: "plan-3", schedule_id: "schedule-1", week_start: "2026-08-24", window_end: "2026-10-04", status: "draft" as const, notes: null, locked_at: null, commitments: [] };
    const user = userEvent.setup();
    vi.spyOn(api, "post").mockImplementation((path) => path.endsWith("/weekly-plans") ? Promise.resolve(createdPlan) : Promise.resolve({}));
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    await user.type(screen.getByLabelText("Inicio del plan (lunes)"), "2026-08-24");
    await user.click(screen.getByRole("button", { name: "Crear plan de 6 semanas" }));
    await waitFor(() => expect(screen.getByLabelText("Plan semanal activo")).toHaveValue("plan-3"));
    expect(screen.getByText("Comprometer trabajo · 2026-08-24 a 2026-10-04")).toBeInTheDocument();
  });

  it("mantiene una causa de incumplimiento independiente por compromiso", async () => {
    const lockedSchedule: Schedule = { ...schedule, weekly_plans: schedule.weekly_plans.map((plan) => plan.id === "plan-1" ? { ...plan, status: "locked", commitments: [...plan.commitments, { id: "commitment-3", weekly_plan_id: "plan-1", activity_id: "activity-2", committed_quantity: "1.000000", status: "planned", failure_reason: null, notes: null }] } : plan) };
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patch").mockResolvedValue({});
    renderSchedules({ schedules: [lockedSchedule] });
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    await user.selectOptions(screen.getByLabelText("Causa de incumplimiento para Cimentación"), "clima");
    expect(screen.getByLabelText("Causa de incumplimiento para Excavación manual")).toHaveValue("materiales");
    await user.click(screen.getByRole("button", { name: "Marcar no cumplido Cimentación" }));
    expect(patch).toHaveBeenCalledWith("/schedules/schedule-1/commitments/commitment-3", { status: "not_completed", failure_reason: "clima", notes: null });
  });

  it("confirma acciones irreversibles y explica cantidades inválidas", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const post = vi.spyOn(api, "post").mockResolvedValue({});
    const patch = vi.spyOn(api, "patch").mockResolvedValue({});
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    await user.click(screen.getByRole("button", { name: "Bloquear plan" }));
    await user.click(screen.getByRole("button", { name: "Liberar Confirmar acero" }));
    expect(post.mock.calls.some(([path]) => String(path).endsWith("/lock"))).toBe(false);
    expect(patch).not.toHaveBeenCalled();
    expect(confirm).toHaveBeenCalledTimes(2);

    await user.type(screen.getByLabelText("Cantidad comprometida"), "2,4,1");
    await user.click(screen.getByRole("button", { name: "Añadir compromiso" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("hasta 6 decimales");
    expect(post.mock.calls.some(([path]) => String(path).includes("/commitments"))).toBe(false);
  });

  it("separa el error de PPC de un plan aún sin cierre", async () => {
    const user = userEvent.setup();
    const { get } = renderSchedules({ ppcError: new ApiError("No se pudo calcular PPC", 503) });
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo calcular PPC");
    expect(screen.queryByText("PPC sin cierre")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar PPC" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/schedules/schedule-1/ppc")).toHaveLength(2));
  });

  it("muestra carga de PPC sin adelantar estados vacíos mientras la consulta está pendiente", async () => {
    let resolvePpc: ((value: SchedulePpc[]) => void) | undefined;
    const ppcPromise = new Promise<SchedulePpc[]>((resolve) => { resolvePpc = resolve; });
    const user = userEvent.setup();
    renderSchedules({ ppcPromise });
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Cargando PPC");
    expect(screen.queryByText("PPC sin cierre")).not.toBeInTheDocument();
    expect(screen.queryByText("El historial aparecerá cuando cierres compromisos de un plan bloqueado.")).not.toBeInTheDocument();

    await act(async () => { resolvePpc?.([]); await ppcPromise; });
    expect(await screen.findByText("PPC sin cierre")).toBeInTheDocument();
    expect(screen.getByText("El historial aparecerá cuando cierres compromisos de un plan bloqueado.")).toBeInTheDocument();
  });

  it("evita doble envío mientras bloquea un plan", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let finishLock: (() => void) | undefined;
    const post = vi.spyOn(api, "post").mockImplementation((path) => String(path).endsWith("/lock") ? new Promise((resolve) => { finishLock = () => resolve({}); }) : Promise.resolve({}));
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    const lockButton = screen.getByRole("button", { name: "Bloquear plan" });
    await user.click(lockButton);
    expect(lockButton).toBeDisabled();
    expect(screen.getByRole("button", { name: "Añadir compromiso" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Retirar compromiso Excavación manual" })).toBeDisabled();
    await user.click(lockButton);
    expect(post.mock.calls.filter(([path]) => String(path).endsWith("/lock"))).toHaveLength(1);
    await act(async () => { finishLock?.(); });
  });

  it("impide bloquear o retirar mientras añade un compromiso", async () => {
    let finishAdd: (() => void) | undefined;
    const post = vi.spyOn(api, "post").mockImplementation((path) => String(path).endsWith("/commitments") ? new Promise((resolve) => { finishAdd = () => resolve({}); }) : Promise.resolve({}));
    const user = userEvent.setup();
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    await user.type(screen.getByLabelText("Cantidad comprometida"), "1,5");
    await user.click(screen.getByRole("button", { name: "Añadir compromiso" }));

    expect(screen.getByRole("button", { name: "Añadir compromiso" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Bloquear plan" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Retirar compromiso Excavación manual" })).toBeDisabled();
    expect(post.mock.calls.filter(([path]) => String(path).endsWith("/commitments"))).toHaveLength(1);
    await act(async () => { finishAdd?.(); });
  });

  it("impide añadir o bloquear mientras retira un compromiso", async () => {
    let finishWithdraw: (() => void) | undefined;
    const remove = vi.spyOn(api, "delete").mockImplementation(() => new Promise((resolve) => { finishWithdraw = () => resolve(undefined); }));
    const user = userEvent.setup();
    renderSchedules();
    await user.click(await screen.findByRole("button", { name: "Plan de 6 semanas" }));
    await user.click(screen.getByRole("button", { name: "Retirar compromiso Excavación manual" }));

    expect(screen.getByRole("button", { name: "Retirar compromiso Excavación manual" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Añadir compromiso" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Bloquear plan" })).toBeDisabled();
    expect(remove).toHaveBeenCalledTimes(1);
    await act(async () => { finishWithdraw?.(); });
  });

  it("conserva el payload cuando reintenta una generación fallida", async () => {
    const user = userEvent.setup(); const post = vi.spyOn(api, "post").mockRejectedValueOnce(new ApiError("El presupuesto dejó de estar publicado.", 409)).mockResolvedValue(schedule); renderSchedules({ schedules: [] }); await screen.findByRole("option", { name: "Casa Río" }); await user.selectOptions(screen.getByLabelText("Presupuesto publicado"), "budget-1"); await user.click(screen.getByRole("checkbox", { name: "Excavación manual" })); await user.click(screen.getByRole("button", { name: "Generar cronograma" })); expect(await screen.findByRole("alert")).toHaveTextContent("El presupuesto dejó de estar publicado."); await user.click(screen.getByRole("button", { name: "Reintentar generación" })); await waitFor(() => expect(post).toHaveBeenCalledTimes(2)); expect(post.mock.calls[1]).toEqual(post.mock.calls[0]);
  });

  it("explica el error de cronogramas y permite reintentar con controles accesibles", async () => {
    const user = userEvent.setup(); const { get } = renderSchedules({ scheduleError: new ApiError("Sin conexión", 503) }); expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar los cronogramas"); await user.click(screen.getByRole("button", { name: "Reintentar cronogramas" })); await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/schedules")).toHaveLength(2)); expect(screen.queryByRole("tablist")).not.toBeInTheDocument(); expect(screen.getByRole("group", { name: "Vistas de cronograma" })).toBeInTheDocument(); expect(screen.getByRole("button", { name: "Gantt" })).toHaveAttribute("aria-pressed", "true");
  });
});
