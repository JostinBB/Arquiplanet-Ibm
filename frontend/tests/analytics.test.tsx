import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AnalyticsPage } from "../src/modules/analytics/AnalyticsPage";
import { api } from "../src/shared/api";

afterEach(() => vi.restoreAllMocks());

describe("analítica explicable de obra", () => {
  it("muestra costos exactos, curva S y explica faltantes", async () => {
    vi.spyOn(api, "get").mockImplementation((path) => {
      if (path === "/projects") return Promise.resolve([{ id: "p1", name: "Casa Paccha" }]);
      if (path.includes("/overview")) return Promise.resolve({ project_id: "p1", schedule_id: "s1", baseline_id: "b1", status_date: "2026-08-08", formula_version: "1", calculated_at: "2026-08-08T12:00:00Z", warnings: [], earned_value: { bac_cents: 100000, pv_cents: 50000, ev_cents: 40000, ac_cents: 45000, sv_cents: -10000, cv_cents: -5000, spi: "0.800000", cpi: "0.888889", etc_cents: 67500, eac_cents: 112500 }, forecast: { projected_finish: "2026-09-01", warning_codes: [] }, physical_percent: "40.000000", ppc_percent: null, alerts: [] });
      if (path.includes("/s-curve")) return Promise.resolve({ project_id: "p1", schedule_id: "s1", baseline_id: "b1", status_date: "2026-08-08", formula_version: "1", bucket: "week", warnings: [], points: [{ on_date: "2026-08-08", pv_cents: 50000, ev_cents: 40000, ac_cents: 45000 }] });
      if (path.includes("/productivity")) return Promise.resolve([]);
      if (path.includes("/alerts")) return Promise.resolve([]);
      return Promise.resolve([]);
    });
    render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AnalyticsPage /></QueryClientProvider></MemoryRouter>);
    await screen.findByRole("option", { name: "Casa Paccha" });
    await userEvent.selectOptions(screen.getByLabelText("Obra"), "p1");
    expect((await screen.findAllByText("$500,00")).length).toBeGreaterThan(0);
    expect(screen.getByRole("img", { name: "Curva S de costos acumulados" })).toBeInTheDocument();
    expect(screen.getByText("Aún no hay PPC suficiente")).toBeInTheDocument();
    expect(screen.getByText(/Cómo se calcula/)).toBeInTheDocument();
  });
});
