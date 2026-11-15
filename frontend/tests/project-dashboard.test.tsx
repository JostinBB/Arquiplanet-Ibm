import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { ProjectDashboard } from "../src/modules/projects/ProjectDashboard";
import { ApiError, api } from "../src/shared/api";
import type { Project, ProjectDashboardRead } from "../src/shared/types";


const project = {
  id: "project-1", display_number: 1, code: "PRJ-0001", name: "Casa Paccha",
  description: "Vivienda", country: "Ecuador", province: "Azuay", canton: "Cuenca",
  parish: "Paccha", address: null, currency: "USD", base_date: "2026-08-09",
  default_indirect_rate: "0.000000", default_tax_rate: "0.130000", status: "draft",
  archived_at: null,
} satisfies Project;

const baseDashboard: ProjectDashboardRead = {
  project_id: "project-1",
  as_of: "2026-08-09",
  budget_total_cents: null,
  physical_progress_percent: null,
  economic_progress_percent: null,
  planned_start: null,
  forecast_finish: null,
  delay_days: null,
  upcoming_activities: [],
  alerts: [],
  warning_codes: [],
};

function renderDashboard(overrides: Partial<ProjectDashboardRead>, dashboardError?: Error) {
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/projects/project-1") return project;
    if (path.startsWith("/projects/project-1/dashboard")) {
      if (dashboardError) throw dashboardError;
      return { ...baseDashboard, ...overrides };
    }
    throw new Error(`Ruta inesperada: ${path}`);
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ProjectDashboard projectId="project-1" />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("muestra métricas reales y próximas actividades", async () => {
  renderDashboard({
    budget_total_cents: 12_500_000,
    physical_progress_percent: "32.500000",
    economic_progress_percent: "28.250000",
    planned_start: "2026-08-10",
    forecast_finish: "2026-12-12",
    delay_days: 3,
    upcoming_activities: [{
      id: "activity-1", name: "Excavación de cimientos", planned_start: "2026-08-10",
      planned_finish: "2026-08-12", forecast_start: "2026-08-11", forecast_finish: "2026-08-14",
      is_critical: true, status: "planned",
    }],
  });

  expect(await screen.findByRole("heading", { name: "Casa Paccha" })).toBeInTheDocument();
  expect(screen.getByText("$125.000,00")).toBeInTheDocument();
  expect(screen.getByText("32,5%")).toBeInTheDocument();
  expect(screen.getByText("28,25%")).toBeInTheDocument();
  expect(screen.getByText("3 días de retraso")).toBeInTheDocument();
  expect(screen.getByText("Excavación de cimientos")).toBeInTheDocument();
  expect(screen.getByText("Ruta crítica")).toBeInTheDocument();
});

it("explica N/D y ofrece la siguiente acción", async () => {
  renderDashboard({
    budget_total_cents: null,
    warning_codes: ["BUDGET_MISSING", "SCHEDULE_MISSING"],
  });

  expect((await screen.findAllByText("N/D")).length).toBeGreaterThan(0);
  expect(screen.getByRole("link", { name: "Crear presupuesto" })).toHaveAttribute("href", "/budgets");
  expect(screen.getByRole("link", { name: "Crear cronograma" })).toHaveAttribute("href", "/schedules");
});

it("muestra un error accionable si el tablero no carga", async () => {
  renderDashboard({}, new ApiError("No se pudo consultar el tablero", 503));

  expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo consultar el tablero");
  expect(screen.getByRole("link", { name: "Volver a proyectos" })).toHaveAttribute("href", "/projects");
});
