import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BudgetEditor } from "../src/modules/budgets/BudgetEditor";
import { CostSummary } from "../src/modules/budgets/CostSummary";
import { api } from "../src/shared/api";
import type { Apu, Budget, Unit } from "../src/shared/types";

const budget: Budget = {
  id: "budget-1", display_number: 1, project_id: "project-1", code: "PRES-001", name: "Casa Bellavista",
  revision_number: 1, previous_budget_id: null, base_date: "2026-07-31", status: "draft",
  direct_total_cents: 100000, adjustment_total_cents: 25000, total_cents: 125000,
  published_at: null, row_version: 3, archived_at: null, sections: [],
  adjustments: [
    { id: "adj-1", budget_id: "budget-1", name: "Indirectos", cost_type: "indirect", kind: "percentage", sort_order: 1, rate: "0.120000", fixed_cents: null, base: "direct", amount_cents: 12000 },
    { id: "adj-2", budget_id: "budget-1", name: "IVA", cost_type: "tax", kind: "percentage", sort_order: 2, rate: "0.130000", fixed_cents: null, base: "direct", amount_cents: 13000 },
  ],
};

const cubicMeter: Unit = {
  id: "unit-m3", code: "m3", name: "Metro cúbico", symbol: "m3",
  dimension: "volume", display_precision: 3, archived_at: null,
};

const publishedApu: Apu = {
  id: "apu-foundation", display_number: 1, code: "APU-0401", name: "Hormigón de cimentación",
  description: "Hormigón simple para zapatas", output_unit_id: cubicMeter.id,
  scope: "general", project_id: null, source_apu_id: null,
  classification: "cimentacion", status: "published", archived_at: null,
  versions: [{
    id: "apu-version-published", apu_id: "apu-foundation", version_number: 2,
    status: "published", base_date: "2026-07-31", direct_cost_cents: 1000,
    category_subtotals_cents: {}, indirect_rate: "0.150000", indirect_cost_cents: 150,
    other_indirect_cents: 0, unit_price_cents: 1150, notes: null, change_reason: null,
    published_at: "2026-07-31T10:00:00Z", row_version: 2, components: [],
  }],
};

const otherProjectApu: Apu = {
  ...publishedApu,
  id: "apu-other-project",
  code: "APU-9999",
  scope: "project",
  project_id: "project-2",
  versions: [{ ...publishedApu.versions![0], id: "other-project-version", apu_id: "apu-other-project" }],
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function renderEditor(editorBudget: Budget, apus: Apu[], units: Unit[]) {
  vi.spyOn(api, "get").mockResolvedValue([]);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <BudgetEditor initialBudget={editorBudget} apus={apus} units={units} onChanged={() => undefined} />
    </QueryClientProvider>,
  );
}

describe("resumen del presupuesto", () => {
  it("muestra directos, indirectos, impuestos y total de forma independiente", () => {
    render(<CostSummary budget={budget} />);
    for (const label of ["Costos directos", "Indirectos", "Impuestos", "Total estimado"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText("$1.250,00")).toBeInTheDocument();
  });

  it("crea un capítulo oficial y autocompleta una partida desde un APU publicado", async () => {
    const user = userEvent.setup();
    const section = {
      id: "section-1", budget_id: budget.id, parent_id: null, code: "04",
      name: "Cimentación", classification: "cimentacion" as const, sort_order: 1, items: [],
    };
    const withSection = { ...budget, sections: [section], row_version: 4 };
    const post = vi.spyOn(api, "post").mockResolvedValueOnce(withSection).mockResolvedValueOnce(withSection);

    renderEditor(budget, [publishedApu, otherProjectApu], [cubicMeter]);

    await user.click(screen.getByRole("button", { name: /rubro/i }));
    expect(screen.queryByLabelText(/^código$/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^nombre$/i)).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/clasificación/i), "cimentacion");
    await user.click(screen.getByRole("button", { name: /guardar capítulo/i }));

    expect(post).toHaveBeenNthCalledWith(1, "/budgets/budget-1/sections", {
      classification: "cimentacion",
      parent_id: null,
      row_version: 3,
    });

    await user.click(screen.getByRole("button", { name: /partida/i }));
    expect(screen.queryByRole("option", { name: /APU-9999/i })).not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: /APU 01 · Hormigón de cimentación/i })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/apu publicado/i), "apu-version-published");

    expect(screen.getByLabelText(/unidad/i)).toHaveValue("m3");
    expect(screen.getByLabelText(/descripción/i)).toHaveValue("Hormigón de cimentación");
    expect(screen.getByText(/precio unitario.*\$11,50/i)).toBeInTheDocument();

    await user.clear(screen.getByLabelText(/cantidad/i));
    await user.type(screen.getByLabelText(/cantidad/i), "2,5");
    await user.click(screen.getByRole("button", { name: /guardar partida/i }));

    expect(post).toHaveBeenNthCalledWith(2, "/budgets/budget-1/sections/section-1/items", expect.objectContaining({
      quantity: "2.500000", apu_version_id: "apu-version-published",
      description: "Hormigón de cimentación",
    }));
  });

  it("resume costos por clasificación y enlaza cada partida con su APU fuente", () => {
    const classifiedBudget: Budget = {
      ...budget,
      sections: [{
        id: "section-1", budget_id: budget.id, parent_id: null, code: "CIM", name: "CIMENTACIÓN",
        classification: "cimentacion", sort_order: 1,
        items: [{
          id: "item-1", section_id: "section-1", code: "APU-0401", description: publishedApu.name,
          quantity: "1.000000", unit_id: cubicMeter.id, apu_version_id: "apu-version-published",
          unit_price_cents: 1150, subtotal_cents: 1150, sort_order: 1,
        }],
      }],
    };

    renderEditor(classifiedBudget, [publishedApu], [cubicMeter]);

    const summary = screen.getByRole("heading", { name: /resumen por clasificación/i }).closest("section")!;
    expect(within(summary).getByText("CIMENTACIÓN")).toBeInTheDocument();
    expect(within(summary).getByText("$11,50")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /APU 01 · Versión 2/i })).toHaveAttribute("href", "/apus?apu=apu-foundation&version=apu-version-published");
    expect(screen.queryByText("APU-0401")).not.toBeInTheDocument();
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

  it("rechaza centavos fijos fuera del rango seguro antes de llamar a la API", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post");
    renderEditor(budget, [], []);

    await user.click(screen.getByRole("button", { name: /ajuste/i }));
    await user.selectOptions(screen.getByLabelText(/^tipo$/i), "fixed");
    await user.type(screen.getByLabelText(/^nombre$/i), "Imprevistos");
    const cents = screen.getByLabelText(/centavos fijos/i);
    await user.clear(cents);
    await user.type(cents, "9007199254740992");
    await user.click(screen.getByRole("button", { name: /guardar ajuste/i }));

    expect(await screen.findByText(/demasiado grande/i)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });
});
