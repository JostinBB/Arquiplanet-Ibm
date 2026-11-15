import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { ApuEditor } from "../src/modules/apus/ApuEditor";
import { api } from "../src/shared/api";
import type { Apu } from "../src/shared/types";

const apu: Apu = {
  id: "apu-1", display_number: 1, code: "APU-001", name: "Hormigón simple", description: null,
  output_unit_id: "unit-1", scope: "general", project_id: null, source_apu_id: null,
  classification: "cimentacion", status: "draft", archived_at: null,
  versions: [{
    id: "version-1", apu_id: "apu-1", version_number: 1, status: "draft",
    base_date: "2026-07-31", direct_cost_cents: 6577, category_subtotals_cents: { material: 6577 },
    indirect_rate: "0.000000", indirect_cost_cents: 0, other_indirect_cents: 0, unit_price_cents: 6577,
    notes: null, change_reason: null,
    published_at: null, row_version: 2,
    components: [{ id: "component-1", resource_id: "resource-1", resource_price_id: "price-1", input_quantity: "7.200000", consumption_coefficient: "7.200000", waste_rate: "0.050000", performance: "12.000000", sort_order: 1, unit_price_cents: 870, subtotal_cents: 6577 }],
  }],
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("editor APU", () => {
  it("bloquea componentes después de publicar", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ ...apu.versions![0], status: "published", row_version: 3 });
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><ApuEditor initialApu={apu} resources={[]} units={[]} onChanged={() => undefined} /></QueryClientProvider>);

    await user.click(screen.getByRole("button", { name: "Publicar APU" }));

    expect(await screen.findByText("Publicado")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Agregar componente" })).toBeDisabled();
    post.mockRestore();
  });

  it("solo ofrece precios vigentes en la fecha base", async () => {
    const user = userEvent.setup();
    const resource = { id: "resource-1", display_number: 1, code: "MAT-001", name: "Cemento", category: "material", unit_id: "unit-1", description: null, classification_code: null, archived_at: null } as const;
    const basePrice = { resource_id: resource.id, amount_cents: 870, supplier: null, country: "Ecuador", province: null, canton: null, parish: null, captured_at: "2026-07-20", tax_included: false, tax_rate: null, notes: null };
    vi.spyOn(api, "get").mockResolvedValue([
      { ...basePrice, id: "expired", source: "Expirado", valid_from: "2026-07-01", valid_to: "2026-07-30" },
      { ...basePrice, id: "valid", source: "Vigente", valid_from: "2026-07-31", valid_to: null },
    ]);
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = render(<QueryClientProvider client={queryClient}><ApuEditor initialApu={apu} resources={[resource]} units={[]} onChanged={() => undefined} /></QueryClientProvider>);

    await user.click(view.getByRole("button", { name: "Agregar componente" }));
    await user.selectOptions(view.getByLabelText("Recurso"), resource.id);

    expect(await view.findByRole("option", { name: /Vigente/ })).toBeInTheDocument();
    expect(view.queryByRole("option", { name: /Expirado/ })).not.toBeInTheDocument();
    expect(view.getByLabelText("Fórmula de material o transporte")).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("calcula el costo hora con cantidad por tarifa usando centavos enteros", () => {
    const equipment = { id: "equipment-1", display_number: 2, code: "EQU-001", name: "Mezcladora", category: "equipment", unit_id: "unit-hour", description: null, classification_code: null, archived_at: null } as const;
    const component = { ...apu.versions![0].components[0], resource_id: equipment.id, input_quantity: "2.000000", consumption_coefficient: "1.000000", performance: "0.500000", unit_price_cents: 333, subtotal_cents: 333 };
    const equipmentApu: Apu = { ...apu, versions: [{ ...apu.versions![0], components: [component], category_subtotals_cents: { equipment: 333 }, direct_cost_cents: 333, unit_price_cents: 333 }] };
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><ApuEditor initialApu={equipmentApu} resources={[equipment]} units={[]} onChanged={() => undefined} /></QueryClientProvider>);

    const equipmentSection = screen.getByRole("heading", { name: "Equipo" }).closest("section");
    expect(equipmentSection).not.toBeNull();
    expect(within(equipmentSection!).getByText("$6,66")).toBeInTheDocument();
    expect(within(equipmentSection!).getAllByText("$3,33")).toHaveLength(2);
  });

  it("muestra subtotales por categoría y el precio completo del APU", () => {
    const detailedApu: Apu = {
      ...apu,
      versions: [{
        ...apu.versions![0],
        direct_cost_cents: 1000,
        category_subtotals_cents: { equipment: 125, labor: 275, material: 500, transport: 100 },
        indirect_rate: "0.150000",
        indirect_cost_cents: 150,
        other_indirect_cents: 25,
        unit_price_cents: 1175,
      }],
    };
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><ApuEditor initialApu={detailedApu} resources={[]} units={[]} onChanged={() => undefined} /></QueryClientProvider>);

    expect(screen.getByTestId("subtotal-equipment")).toHaveTextContent("Equipo$1,25");
    expect(screen.getByTestId("direct-cost")).toHaveTextContent("Costo directo$10,00");
    expect(screen.getByTestId("indirect-cost")).toHaveTextContent("Indirectos 15%$1,50");
    expect(screen.getByTestId("apu-unit-price")).toHaveTextContent("Precio unitario del APU$11,75");
    expect(screen.getByLabelText("Fórmula del costo directo")).toBeInTheDocument();
    expect(screen.getByLabelText("Tasa de indirectos")).toHaveValue("0.150000");
    expect(screen.getByLabelText("Otros indirectos USD")).toHaveValue("0,25");
  });
});
