import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CostSummary } from "../src/modules/budgets/CostSummary";
import type { Budget } from "../src/shared/types";

const budget: Budget = {
  id: "budget-1", project_id: "project-1", code: "PRES-001", name: "Casa Bellavista",
  revision_number: 1, previous_budget_id: null, base_date: "2026-07-31", status: "draft",
  direct_total_cents: 100000, adjustment_total_cents: 25000, total_cents: 125000,
  published_at: null, row_version: 3, archived_at: null, sections: [],
  adjustments: [
    { id: "adj-1", budget_id: "budget-1", name: "Indirectos", kind: "percentage", sort_order: 1, rate: "0.120000", fixed_cents: null, base: "direct", amount_cents: 12000 },
    { id: "adj-2", budget_id: "budget-1", name: "IVA", kind: "percentage", sort_order: 2, rate: "0.130000", fixed_cents: null, base: "direct", amount_cents: 13000 },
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
});
