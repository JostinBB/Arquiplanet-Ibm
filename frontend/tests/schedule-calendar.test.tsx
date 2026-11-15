import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScheduleCalendar } from "../src/modules/schedules/ScheduleCalendar";
import { api } from "../src/shared/api";
import { todayIso } from "../src/shared/format";
import type { Schedule } from "../src/shared/types";

const schedule = { id: "s1", project_id: "p1", start_date: "2026-08-01", activities: [{ id: "a1", name: "Cimentación", activity_type: "activity", planned_start: "2026-08-03", planned_finish: "2026-08-07" }], baselines: [{ id: "b1", name: "Contrato", activities: [{ activity_id: "a1", planned_start: "2026-08-01", planned_finish: "2026-08-05" }] }] } as Schedule;

afterEach(() => vi.restoreAllMocks());

describe("calendario plan, real y pronóstico", () => {
  it("explica las tres fechas y permite abrir el parte del día", async () => {
    vi.spyOn(api, "get").mockResolvedValue([{ activity_id: "a1", actual_start: "2026-08-04", actual_finish: null, cumulative_quantity: "2.000000", remaining_duration_days: 3, observed_productivity: "1.000000", status: "in_progress" }]);
    vi.spyOn(api, "post").mockResolvedValue({ schedule_id: "s1", status_date: "2026-08-08", projected_finish: "2026-08-10", warning_codes: [], activities: [{ activity_id: "a1", actual_start: "2026-08-04", actual_finish: null, forecast_start: "2026-08-04", forecast_finish: "2026-08-10", remaining_duration_days: 3, calendar_source: "schedule", warning_codes: [] }] });
    render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ScheduleCalendar schedule={schedule} /></QueryClientProvider></MemoryRouter>);
    expect((await screen.findAllByText("Línea base")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Plan vigente").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Real y pronóstico").length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("link", { name: /Registrar parte/ }));
    expect(screen.getByRole("link", { name: /Registrar parte/ })).toHaveAttribute("href", `/execution?project=p1&date=${todayIso()}`);
  });
});
