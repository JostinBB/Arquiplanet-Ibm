import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InventoryPage } from "../src/modules/inventory/InventoryPage";
import { api } from "../src/shared/api";
import type { InventoryBalance, Project, Resource, Warehouse } from "../src/shared/types";

const projectId = "project-1";
const siteWarehouseId = "warehouse-site";
const projects: Project[] = [{ id: projectId, display_number: 1, code: "OBR-0001", name: "Casa Cumbayá", description: null, country: "Ecuador", province: "Azuay", canton: "Cuenca", parish: null, address: null, currency: "USD", base_date: "2026-08-08", default_indirect_rate: "0", default_tax_rate: "0", status: "active", archived_at: null }];
const warehouses: Warehouse[] = [{ id: siteWarehouseId, display_number: 2, code: "BOD-0002", name: "Bodega de obra", canton_id: "canton-cuenca", parish_id: null, address: null, project_ids: [projectId], default_project_id: projectId, row_version: 1, archived_at: null, created_at: "2026-08-08", updated_at: "2026-08-08" }];
const resources: Resource[] = [
  { id: "resource-cement", display_number: 1, code: "MAT-0001", name: "Cemento", category: "material", inventory_policy: "stockable", unit_id: "unit-kg", description: null, classification_code: null, archived_at: null },
  { id: "resource-mason", display_number: 2, code: "LAB-0001", name: "Maestro albañil", category: "labor", inventory_policy: "non_stock", unit_id: "unit-day", description: null, classification_code: null, archived_at: null },
];
const balances: InventoryBalance[] = [{ warehouse_id: siteWarehouseId, warehouse_name: "Bodega de obra", resource_id: "resource-cement", resource_name: "Cemento", unit_symbol: "kg", inventory_policy: "stockable", project_ids: [projectId], quantity: "4.250000" }];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderInventory() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/projects") return Promise.resolve(projects);
    if (path === "/warehouses") return Promise.resolve(warehouses);
    if (path === "/resources") return Promise.resolve(resources);
    if (path.startsWith("/inventory/balances")) return Promise.resolve(balances);
    if (path === "/inventory/documents") return Promise.resolve([]);
    return Promise.resolve([]);
  });
  return render(<QueryClientProvider client={queryClient}><InventoryPage /></QueryClientProvider>);
}

describe("almacén", () => {
  it("consulta existencias por obra y bodega", async () => {
    const user = userEvent.setup();
    renderInventory();

    expect(await screen.findByRole("heading", { name: "Almacén" })).toBeInTheDocument();
    await screen.findByRole("option", { name: "Casa Cumbayá" });
    await user.selectOptions(screen.getByLabelText("Obra"), projectId);
    await user.selectOptions(screen.getByLabelText("Bodega"), siteWarehouseId);

    expect(api.get).toHaveBeenCalledWith(`/inventory/balances?project_id=${projectId}&warehouse_id=${siteWarehouseId}`);
    expect(await screen.findByText("4,250000 kg")).toBeInTheDocument();
  });

  it("no ofrece servicios dentro de una entrada", async () => {
    const user = userEvent.setup();
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Registrar entrada" }));

    expect(screen.queryByRole("option", { name: "Maestro albañil" })).not.toBeInTheDocument();
    expect(await screen.findByRole("option", { name: "Cemento" })).toBeInTheDocument();
  });
});
