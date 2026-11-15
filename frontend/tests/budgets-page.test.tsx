import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BudgetsPage } from "../src/modules/budgets/BudgetsPage";
import { api } from "../src/shared/api";
import type { Budget, Project } from "../src/shared/types";

const project: Project = {
  id: "project-1", display_number: 1, code: "PRJ-0001", name: "Casa Cuenca", description: null,
  country: "Ecuador", province: "Azuay", canton: "Cuenca", parish: null, address: null,
  currency: "USD", base_date: "2026-08-01", default_indirect_rate: "0.120000",
  default_tax_rate: "0.130000", status: "draft", archived_at: null,
};
const budget: Budget = {
  id: "budget-1", display_number: 1, project_id: project.id, code: "PRES-0001", name: "Presupuesto general",
  revision_number: 1, previous_budget_id: null, base_date: "2026-08-01", status: "draft",
  direct_total_cents: 0, adjustment_total_cents: 0, total_cents: 0, published_at: null,
  row_version: 1, archived_at: null, sections: [], adjustments: [],
};

function renderBudgets(budgets: Budget[] = [budget]) {
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/budgets") return budgets;
    if (path === "/projects") return [project];
    return [];
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><BudgetsPage /></QueryClientProvider>);
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("presupuestos simples", () => {
  it("usa nombres humanos y no muestra códigos técnicos", async () => {
    renderBudgets();
    expect(await screen.findByText("Presupuesto 01 · Revisión 1")).toBeInTheDocument();
    expect(screen.queryByText("PRES-0001")).not.toBeInTheDocument();
  });

  it("crea un presupuesto sin solicitar código", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(budget);
    renderBudgets([]);
    await user.click(screen.getByRole("button", { name: "Nuevo presupuesto" }));

    expect(screen.queryByLabelText(/código/i)).not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Proyecto 01 · Casa Cuenca" })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Proyecto"), project.id);
    expect(screen.getByLabelText("Fecha base")).toHaveValue(project.base_date);
    await user.type(screen.getByLabelText("Nombre"), "Presupuesto general");
    await user.click(screen.getByRole("button", { name: "Crear presupuesto" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/budgets", expect.objectContaining({ project_id: project.id })));
    expect(post.mock.calls[0][1]).not.toHaveProperty("code");
  });
});
