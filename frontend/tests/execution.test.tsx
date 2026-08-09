import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ExecutionPage } from "../src/modules/execution/ExecutionPage";
import { api } from "../src/shared/api";
import type { DailyReport, Schedule } from "../src/shared/types";

const project = { id: "project-1", display_number: 1, code: "01", name: "Casa Paccha", description: null, country: "Ecuador", province: "Azuay", canton: "Cuenca", parish: "Paccha", address: null, currency: "USD", base_date: "2026-08-01", default_indirect_rate: "0.000000", default_tax_rate: "0.000000", status: "active", archived_at: null };
const activity = { id: "activity-1", schedule_id: "schedule-1", parent_id: null, work_calendar_id: null, name: "Hormigón simple", activity_type: "activity", planned_start: "2026-08-01", planned_finish: "2026-08-31", duration_days: 5, planned_quantity: "10.000000", daily_productivity: "2.000000", crews: 1, duration_source: "productivity", early_start: "2026-08-01", early_finish: "2026-08-07", late_start: "2026-08-01", late_finish: "2026-08-07", total_float_days: 0, is_critical: true, status: "planned", sort_order: 1, row_version: 1 };
const schedule: Schedule = { id: "schedule-1", budget_id: "budget-1", project_id: "project-1", work_calendar_id: "calendar-1", name: "Cronograma casa", start_date: "2026-08-01", status: "active", row_version: 1, archived_at: null, activities: [activity], activity_budget_items: [{ activity_id: "activity-1", budget_item_id: "item-1", allocated_quantity: "10.000000" }], dependencies: [], baselines: [], progress_entries: [], constraints: [], weekly_plans: [] };
const report: DailyReport = { id: "report-1", project_id: "project-1", schedule_id: "schedule-1", report_date: "2026-08-08", responsible: "Arq. Jostin", weather: "despejado", working_hours: "8.000000", general_notes: "Jornada normal", non_working_reason: null, status: "draft", corrects_report_id: null, correction_reason: null, published_at: null, row_version: 1, created_at: "2026-08-08T12:00:00Z", updated_at: "2026-08-08T12:00:00Z", activities: [{ id: "entry-1", daily_report_id: "report-1", activity_id: "activity-1", entry_status: "worked", quantity_today: "2.000000", work_hours: "8.000000", crew_size: 4, remaining_duration_days: 3, notes: null, created_at: "2026-08-08T12:00:00Z" }], costs: [] };

function renderExecution() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/projects") return Promise.resolve([project]);
    if (path === "/schedules") return Promise.resolve([schedule]);
    if (path.startsWith("/daily-reports")) return Promise.resolve([]);
    if (path === "/budgets/budget-1") return Promise.resolve({ id: "budget-1", sections: [{ items: [{ id: "item-1", description: "Hormigón simple" }] }] });
    return Promise.resolve([]);
  });
  return render(<MemoryRouter initialEntries={["/execution"]}><QueryClientProvider client={queryClient}><ExecutionPage /></QueryClientProvider></MemoryRouter>);
}

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("arquiplanet.execution.responsible", "Arq. Jostin");
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("partes diarios", () => {
  it("respeta la fecha enviada desde el calendario", async () => {
    const user = userEvent.setup();
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.spyOn(api, "get").mockImplementation((path) => {
      if (path === "/projects") return Promise.resolve([project]);
      if (path === "/schedules") return Promise.resolve([schedule]);
      if (path.startsWith("/daily-reports")) return Promise.resolve([]);
      if (path === "/budgets/budget-1") return Promise.resolve({ id: "budget-1", sections: [] });
      return Promise.resolve([]);
    });
    render(<MemoryRouter initialEntries={["/execution?project=project-1&date=2026-08-15"]}><QueryClientProvider client={queryClient}><ExecutionPage /></QueryClientProvider></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: "Nuevo parte" }));
    expect(screen.getByLabelText("Fecha")).toHaveValue("2026-08-15");
  });

  it("propone responsable anterior y actividades programadas", async () => {
    const user = userEvent.setup();
    renderExecution();
    await screen.findByRole("option", { name: "Casa Paccha" });
    await user.selectOptions(screen.getByLabelText("Obra"), "project-1");
    await user.click(screen.getByRole("button", { name: "Nuevo parte" }));
    expect(screen.getByLabelText("Responsable")).toHaveValue("Arq. Jostin");
    expect(screen.getByRole("checkbox", { name: /Hormigón simple/ })).toBeChecked();
    expect(screen.getByText("1 actividad propuesta")).toBeInTheDocument();
  });

  it("revisa antes de publicar y guarda decimales como texto", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post")
      .mockResolvedValueOnce(report)
      .mockResolvedValueOnce({ ...report, status: "published", row_version: 2 });
    renderExecution();
    await screen.findByRole("option", { name: "Casa Paccha" });
    await user.selectOptions(screen.getByLabelText("Obra"), "project-1");
    await user.click(screen.getByRole("button", { name: "Nuevo parte" }));
    const row = screen.getByRole("group", { name: "Hormigón simple" });
    await user.clear(within(row).getByLabelText("Cantidad ejecutada"));
    await user.type(within(row).getByLabelText("Cantidad ejecutada"), "2,5");
    await user.click(screen.getByRole("button", { name: "Revisar parte" }));
    expect(screen.getByRole("region", { name: "Resumen antes de publicar" })).toHaveTextContent("2,5");
    expect(post).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Guardar y publicar" }));
    await waitFor(() => expect(post).toHaveBeenNthCalledWith(1, "/daily-reports", expect.objectContaining({ activities: [expect.objectContaining({ quantity_today: "2.5" })] })));
    await waitFor(() => expect(post).toHaveBeenNthCalledWith(2, "/daily-reports/report-1/publish"));
    expect(await screen.findByRole("status")).toHaveTextContent("Parte publicado");
  });
});
