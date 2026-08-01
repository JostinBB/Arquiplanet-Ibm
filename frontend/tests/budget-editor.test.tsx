import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BudgetEditor } from "../src/modules/budgets/BudgetEditor";
import { CostSummary } from "../src/modules/budgets/CostSummary";
import { api } from "../src/shared/api";
import type { Budget } from "../src/shared/types";

const budget: Budget = {
  id: "budget-1", project_id: "project-1", code: "PRES-001", name: "Casa Bellavista",
  revision_number: 1, previous_budget_id: null, base_date: "2026-07-31", status: "draft",
  direct_total_cents: 100000, adjustment_total_cents: 25000, total_cents: 125000,
  published_at: null, row_version: 3, archived_at: null, sections: [],
  adjustments: [
    { id: "adj-1", budget_id: "budget-1", name: "Indirectos", cost_type: "indirect", kind: "percentage", sort_order: 1, rate: "0.120000", fixed_cents: null, base: "direct", amount_cents: 12000 },
    { id: "adj-2", budget_id: "budget-1", name: "IVA", cost_type: "tax", kind: "percentage", sort_order: 2, rate: "0.130000", fixed_cents: null, base: "direct", amount_cents: 13000 },
  ],
};

describe("resumen del presupuesto", () => {
  it("muestra directos, indirectos, impuestos y total de forma independiente", () => {
    render(<CostSummary budget={budget} />);
    for (const label of ["Costos directos", "Indirectos", "Impuestos", "Total estimado"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText("$1.250,00")).toBeInTheDocument();
  });

  it("entrega al contenedor el id de una nueva revision", async () => {
    const user = userEvent.setup();
    const published = { ...budget, status: "published" as const };
    const duplicate = {
      ...published,
      id: "budget-2",
      status: "draft" as const,
      revision_number: 2,
      previous_budget_id: published.id,
    };
    const onChanged = vi.fn();
    vi.spyOn(api, "get").mockResolvedValue([]);
    const post = vi.spyOn(api, "post").mockResolvedValue(duplicate);
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={queryClient}>
        <BudgetEditor initialBudget={published} apus={[]} units={[]} onChanged={onChanged} />
      </QueryClientProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Nueva revisión" }));

    expect(post).toHaveBeenCalledWith("/budgets/budget-1/duplicate", { reason: "Nueva revisión" });
    expect(onChanged).toHaveBeenCalledWith(expect.objectContaining({ id: "budget-2" }));
    vi.restoreAllMocks();
  });
});
