import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InventoryPage } from "../src/modules/inventory/InventoryPage";
import { ApiError, api } from "../src/shared/api";
import type { Budget, Canton, InventoryBalance, InventoryDocument, Project, Resource, Warehouse } from "../src/shared/types";
import inventoryStyles from "../src/styles/global.css?raw";

const projectId = "project-1";
const siteWarehouseId = "warehouse-site";
const centralWarehouseId = "warehouse-central";
const projects: Project[] = [{ id: projectId, display_number: 1, code: "OBR-0001", name: "Casa Cumbayá", description: null, country: "Ecuador", province: "Azuay", canton: "Cuenca", parish: null, address: null, currency: "USD", base_date: "2026-08-08", default_indirect_rate: "0", default_tax_rate: "0", status: "active", archived_at: null }];
const warehouses: Warehouse[] = [{ id: siteWarehouseId, display_number: 2, code: "BOD-0002", name: "Bodega de obra", canton_id: "canton-cuenca", parish_id: null, address: null, project_ids: [projectId], default_project_id: projectId, row_version: 1, archived_at: null, created_at: "2026-08-08", updated_at: "2026-08-08" }];
const resources: Resource[] = [
  { id: "resource-cement", display_number: 1, code: "MAT-0001", name: "Cemento", category: "material", inventory_policy: "stockable", unit_id: "unit-kg", description: null, classification_code: null, archived_at: null },
  { id: "resource-mason", display_number: 2, code: "LAB-0001", name: "Maestro albañil", category: "labor", inventory_policy: "non_stock", unit_id: "unit-day", description: null, classification_code: null, archived_at: null },
];
const balances: InventoryBalance[] = [{ warehouse_id: siteWarehouseId, warehouse_name: "Bodega de obra", resource_id: "resource-cement", resource_name: "Cemento", unit_symbol: "kg", inventory_policy: "stockable", project_ids: [projectId], quantity: "4.250000" }];
const cantons: Canton[] = [{ id: "canton-cuenca", province_id: "province-azuay", name: "Cuenca" }];
const draftDocument: InventoryDocument = { id: "document-1", display_number: 1, document_type: "receipt", status: "draft", project_id: null, occurred_on: "2026-08-08", reference: null, responsible: "Bodega", reason: null, reverses_document_id: null, posted_at: null, row_version: 1, created_at: "2026-08-08", updated_at: "2026-08-08", movements: [] };
const publishedBudget: Budget = {
  id: "budget-published", display_number: 1, project_id: projectId, code: "PRES-INTERNO", name: "Presupuesto de la vivienda",
  revision_number: 1, previous_budget_id: null, base_date: "2026-08-08", status: "published", direct_total_cents: 10000,
  adjustment_total_cents: 0, total_cents: 10000, published_at: "2026-08-08", row_version: 2, archived_at: null, adjustments: [],
  sections: [{
    id: "section-foundations", budget_id: "budget-published", parent_id: null, code: "SEC-INTERNA", name: "Cimentación",
    classification: "cimentacion", sort_order: 0,
    items: [{ id: "budget-item-concrete", section_id: "section-foundations", code: "ITEM-INTERNO", description: "Hormigón para plintos", quantity: "12.000000", unit_id: "unit-m3", apu_version_id: "apu-version-1", unit_price_cents: 100, subtotal_cents: 1200, sort_order: 0 }],
  }],
};
const draftBudget: Budget = {
  ...publishedBudget,
  id: "budget-draft",
  code: "BORRADOR-INTERNO",
  name: "Presupuesto todavía en edición",
  status: "draft",
  published_at: null,
  sections: [{
    ...publishedBudget.sections[0],
    id: "section-draft",
    budget_id: "budget-draft",
    items: [{ ...publishedBudget.sections[0].items[0], id: "budget-item-draft", section_id: "section-draft", description: "Partida aún no publicada" }],
  }],
};
const postedDocument: InventoryDocument = {
  ...draftDocument,
  id: "document-posted",
  document_type: "consumption",
  status: "posted",
  project_id: projectId,
  posted_at: "2026-08-08",
  movements: [{
    id: "movement-posted", document_id: "document-posted", warehouse_id: siteWarehouseId, resource_id: "resource-cement",
    budget_item_id: "budget-item-concrete", quantity_delta: "-1.000000", unit_cost_cents: 100, total_cost_cents: 100,
    notes: null, sort_order: 0, created_at: "2026-08-08",
  }],
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderInventory(options: { documents?: InventoryDocument[]; warehouseRows?: Warehouse[]; budgets?: Budget[]; errors?: Partial<Record<"projects" | "warehouses" | "resources" | "cantons", Error>> } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const get = vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/projects") return options.errors?.projects ? Promise.reject(options.errors.projects) : Promise.resolve(projects);
    if (path === "/warehouses") return options.errors?.warehouses ? Promise.reject(options.errors.warehouses) : Promise.resolve(options.warehouseRows ?? warehouses);
    if (path === "/resources") return options.errors?.resources ? Promise.reject(options.errors.resources) : Promise.resolve(resources);
    if (path.startsWith("/inventory/balances")) return Promise.resolve(balances);
    if (path === "/inventory/documents") return Promise.resolve(options.documents ?? []);
    if (path.startsWith("/budgets?project_id=")) return Promise.resolve(options.budgets ?? [publishedBudget, draftBudget]);
    if (path === "/locations/cantons?province=Azuay") return options.errors?.cantons ? Promise.reject(options.errors.cantons) : Promise.resolve(cantons);
    return Promise.resolve([]);
  });
  return { ...render(<QueryClientProvider client={queryClient}><InventoryPage /></QueryClientProvider>), get, queryClient };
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

  it("guarda una entrada en el documento atómico con cantidad decimal como texto", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(draftDocument);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Registrar entrada" }));
    const form = await screen.findByRole("form", { name: "Registrar entrada" });
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Recurso/ }), "resource-cement");
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Bodega$/ }), siteWarehouseId);
    await user.type(within(form).getByLabelText("Cantidad"), "4,25");
    await user.type(within(form).getByLabelText("Responsable"), "Bodega central");
    await user.click(within(form).getByRole("button", { name: "Guardar borrador" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/inventory/documents/with-movements", {
      document: expect.objectContaining({ document_type: "receipt", responsible: "Bodega central" }),
      movements: [expect.objectContaining({ warehouse_id: siteWarehouseId, resource_id: "resource-cement", quantity_delta: "4.25", sort_order: 0 })],
    }));
  });

  it("rechaza centavos fuera del rango seguro antes de enviar el movimiento", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(draftDocument);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Registrar entrada" }));
    const form = await screen.findByRole("form", { name: "Registrar entrada" });
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Recurso/ }), "resource-cement");
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Bodega$/ }), siteWarehouseId);
    await user.type(within(form).getByLabelText("Cantidad"), "1");
    await user.type(within(form).getByLabelText("Responsable"), "Bodega central");
    await user.type(within(form).getByLabelText("Valor unitario en centavos"), "9007199254740992");
    await user.click(within(form).getByRole("button", { name: "Guardar borrador" }));

    expect(await within(form).findByRole("alert")).toHaveTextContent("demasiado grande");
    expect(post).not.toHaveBeenCalled();
  });

  it("impide trasladar hacia la misma bodega antes de enviar el documento", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(draftDocument);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Movimientos 0" }));
    await user.click(screen.getByRole("button", { name: "Enviar a obra" }));
    const form = await screen.findByRole("form", { name: "Enviar a obra" });
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Recurso/ }), "resource-cement");
    await user.selectOptions(within(form).getByLabelText("Bodega de salida"), siteWarehouseId);
    await user.selectOptions(within(form).getByLabelText("Bodega de llegada"), siteWarehouseId);
    await user.type(within(form).getByLabelText("Cantidad"), "1");
    await user.type(within(form).getByLabelText("Responsable"), "Bodega central");
    await user.click(within(form).getByRole("button", { name: "Guardar borrador" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("La bodega de salida y llegada deben ser distintas.");
    expect(post).not.toHaveBeenCalled();
  });

  it("envía un traslado como dos movimientos opuestos dentro del mismo documento", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(draftDocument);
    const centralWarehouse: Warehouse = { ...warehouses[0], id: centralWarehouseId, name: "Bodega central", display_number: 3, code: "BOD-0003", default_project_id: null };
    renderInventory({ warehouseRows: [...warehouses, centralWarehouse] });

    await user.click(await screen.findByRole("button", { name: "Movimientos 0" }));
    await user.click(screen.getByRole("button", { name: "Enviar a obra" }));
    const form = await screen.findByRole("form", { name: "Enviar a obra" });
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Recurso/ }), "resource-cement");
    await user.selectOptions(within(form).getByLabelText("Bodega de salida"), centralWarehouseId);
    await user.selectOptions(within(form).getByLabelText("Bodega de llegada"), siteWarehouseId);
    await user.type(within(form).getByLabelText("Cantidad"), "2,5");
    await user.type(within(form).getByLabelText("Responsable"), "Bodega central");
    await user.click(within(form).getByRole("button", { name: "Guardar borrador" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/inventory/documents/with-movements",
      expect.objectContaining({
        document: expect.objectContaining({ document_type: "transfer" }),
        movements: [
          expect.objectContaining({ warehouse_id: centralWarehouseId, quantity_delta: "-2.5" }),
          expect.objectContaining({ warehouse_id: siteWarehouseId, quantity_delta: "2.5" }),
        ],
      }),
    ));
  });

  it("asocia opcionalmente un consumo a una partida publicada de la obra sin mostrar códigos internos", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ ...draftDocument, document_type: "consumption", project_id: projectId });
    const { get } = renderInventory();

    await user.click(await screen.findByRole("button", { name: "Movimientos 0" }));
    await user.click(screen.getByRole("button", { name: "Registrar consumo" }));
    const form = await screen.findByRole("form", { name: "Registrar consumo" });
    const budgetItem = within(form).getByRole("combobox", { name: /^Partida del presupuesto/ });

    expect(budgetItem).toBeDisabled();
    expect(get.mock.calls.some(([path]) => path.startsWith("/budgets?project_id="))).toBe(false);
    await user.selectOptions(within(form).getByRole("combobox", { name: "Obra" }), projectId);
    expect(await within(form).findByRole("option", { name: "Hormigón para plintos" })).toBeInTheDocument();
    expect(within(form).queryByRole("option", { name: "Partida aún no publicada" })).not.toBeInTheDocument();
    expect(within(form).queryByText("ITEM-INTERNO")).not.toBeInTheDocument();
    expect(within(form).queryByText("PRES-INTERNO")).not.toBeInTheDocument();
    expect(get).toHaveBeenCalledWith(`/budgets?project_id=${projectId}`);
    expect(budgetItem).not.toBeRequired();

    await user.selectOptions(within(form).getByRole("combobox", { name: /^Recurso/ }), "resource-cement");
    await user.selectOptions(within(form).getByRole("combobox", { name: /^Bodega$/ }), siteWarehouseId);
    await user.selectOptions(budgetItem, "budget-item-concrete");
    await user.type(within(form).getByLabelText("Cantidad"), "1,5");
    await user.type(within(form).getByLabelText("Responsable"), "Residente de obra");
    await user.click(within(form).getByRole("button", { name: "Guardar borrador" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/inventory/documents/with-movements", {
      document: expect.objectContaining({ document_type: "consumption", project_id: projectId }),
      movements: [expect.objectContaining({ budget_item_id: "budget-item-concrete", quantity_delta: "-1.5" })],
    }));
  });

  it("publica un borrador desde la lista de movimientos", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ ...draftDocument, status: "posted" });
    renderInventory({ documents: [draftDocument] });

    await user.click(await screen.findByRole("button", { name: "Movimientos 1" }));
    await user.click(screen.getByRole("button", { name: "Publicar" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/inventory/documents/document-1/post"));
  });

  it("explica un rechazo al publicar y permite reintentar la fila", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post")
      .mockRejectedValueOnce(new ApiError("La publicación dejaría existencias negativas.", 409))
      .mockResolvedValue({ ...draftDocument, status: "posted" });
    renderInventory({ documents: [draftDocument] });

    await user.click(await screen.findByRole("button", { name: "Movimientos 1" }));
    await user.click(screen.getByRole("button", { name: "Publicar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("existencias negativas");
    await user.click(screen.getByRole("button", { name: "Reintentar publicación" }));
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  });

  it("revierte un documento publicado solo después de confirmar un motivo e invalida saldos y movimientos", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ ...postedDocument, id: "reversal-1", document_type: "reversal", reverses_document_id: postedDocument.id });
    const { queryClient } = renderInventory({ documents: [postedDocument] });
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    await user.click(await screen.findByRole("button", { name: "Movimientos 1" }));
    await user.click(screen.getByRole("button", { name: "Revertir" }));
    expect(post).not.toHaveBeenCalled();

    const reason = screen.getByLabelText("Motivo de la reversión");
    const confirm = screen.getByRole("button", { name: "Confirmar reversión" });
    expect(confirm).toBeDisabled();
    await user.type(reason, "Consumo registrado en la obra equivocada");
    await user.click(confirm);

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/inventory/documents/document-posted/reverse",
      { reason: "Consumo registrado en la obra equivocada" },
    ));
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inventory-documents"] }));
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["inventory-balances"] });
  });

  it("explica un fallo de reversión y permite reintentar con el mismo motivo", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post")
      .mockRejectedValueOnce(new ApiError("La bodega fue archivada y no admite la reversión.", 409))
      .mockResolvedValue({ ...postedDocument, id: "reversal-1", document_type: "reversal", reverses_document_id: postedDocument.id });
    renderInventory({ documents: [postedDocument] });

    await user.click(await screen.findByRole("button", { name: "Movimientos 1" }));
    await user.click(screen.getByRole("button", { name: "Revertir" }));
    await user.type(screen.getByLabelText("Motivo de la reversión"), "Corrección del consumo");
    await user.click(screen.getByRole("button", { name: "Confirmar reversión" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("La bodega fue archivada");
    await user.click(screen.getByRole("button", { name: "Reintentar reversión" }));
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
    expect(post).toHaveBeenLastCalledWith(
      "/inventory/documents/document-posted/reverse",
      { reason: "Corrección del consumo" },
    );
  });

  it("crea y archiva una bodega con acciones explícitas", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(warehouses[0]);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Bodegas 1" }));
    await user.click(screen.getByRole("button", { name: "Nueva bodega" }));
    const form = await screen.findByRole("form", { name: "Crear bodega" });
    await user.type(within(form).getByLabelText("Nombre"), "Bodega norte");
    await user.selectOptions(within(form).getByLabelText("Cantón"), "canton-cuenca");
    await user.click(within(form).getByRole("button", { name: "Guardar bodega" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/warehouses", expect.objectContaining({ name: "Bodega norte", canton_id: "canton-cuenca" })));

    await user.click(screen.getByRole("button", { name: "Archivar Bodega de obra" }));
    expect(post).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Confirmar archivo de Bodega de obra" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(`/warehouses/${siteWarehouseId}/archive`));
  });

  it("muestra el error de archivo y permite reintentar", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockRejectedValueOnce(new ApiError("No se puede archivar una bodega con movimientos pendientes.", 409)).mockResolvedValue(warehouses[0]);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Bodegas 1" }));
    await user.click(screen.getByRole("button", { name: "Archivar Bodega de obra" }));
    await user.click(screen.getByRole("button", { name: "Confirmar archivo de Bodega de obra" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se puede archivar una bodega con movimientos pendientes.");
    await user.click(screen.getByRole("button", { name: "Reintentar archivo" }));
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  });

  it("usa botones normales para cambiar de vista y conserva controles etiquetados", async () => {
    renderInventory();

    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Vistas de almacén" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Existencias 1" })).toBeInTheDocument();
    expect(screen.getByLabelText("Obra")).toBeInTheDocument();
    expect(screen.getByLabelText("Bodega")).toBeInTheDocument();
  });

  it("explica el fallo de obras y permite reintentar la consulta", async () => {
    const user = userEvent.setup();
    const { get } = renderInventory({ errors: { projects: new Error("La conexión con obras falló.") } });

    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar las obras.");
    await user.click(screen.getByRole("button", { name: "Reintentar obras" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/projects")).toHaveLength(2));
  });

  it("muestra una sola alerta de obras al abrir Bodegas", async () => {
    const user = userEvent.setup();
    renderInventory({ errors: { projects: new Error("La conexión con obras falló.") } });

    await user.click(await screen.findByRole("button", { name: "Bodegas 1" }));

    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent("No se pudieron cargar las obras.");
  });

  it("explica el fallo de bodegas y permite reintentar desde Bodegas", async () => {
    const user = userEvent.setup();
    const { get } = renderInventory({ errors: { warehouses: new Error("La conexión con bodegas falló.") } });

    await user.click(await screen.findByRole("button", { name: "Bodegas 0" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar las bodegas.");
    await user.click(screen.getByRole("button", { name: "Reintentar bodegas" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/warehouses")).toHaveLength(2));
  });

  it("explica fallos de recursos y bodegas antes de registrar un movimiento", async () => {
    const user = userEvent.setup();
    const { get } = renderInventory({ errors: { resources: new Error("Sin recursos"), warehouses: new Error("Sin bodegas") } });

    await user.click(await screen.findByRole("button", { name: "Registrar entrada" }));
    expect(await screen.findByText("No se pudieron cargar los recursos.")).toBeInTheDocument();
    expect(screen.getByText("No se pudieron cargar las bodegas para registrar movimientos.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar recursos" }));
    await user.click(screen.getByRole("button", { name: "Reintentar bodegas del movimiento" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/resources")).toHaveLength(2));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/warehouses")).toHaveLength(2));
  });

  it("permite cancelar la confirmación antes de archivar", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(warehouses[0]);
    renderInventory();

    await user.click(await screen.findByRole("button", { name: "Bodegas 1" }));
    await user.click(screen.getByRole("button", { name: "Archivar Bodega de obra" }));
    await user.click(screen.getByRole("button", { name: "Cancelar archivo de Bodega de obra" }));

    expect(post).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Archivar Bodega de obra" })).toBeInTheDocument();
  });

  it("explica el fallo de cantones y permite reintentar al crear una bodega", async () => {
    const user = userEvent.setup();
    const { get } = renderInventory({ errors: { cantons: new Error("La conexión con cantones falló.") } });

    await user.click(await screen.findByRole("button", { name: "Bodegas 1" }));
    await user.click(screen.getByRole("button", { name: "Nueva bodega" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar los cantones.");
    await user.click(screen.getByRole("button", { name: "Reintentar cantones" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => path === "/locations/cantons?province=Azuay")).toHaveLength(2));
  });

  it("marca publicar y archivar como acciones accesibles de inventario", async () => {
    const user = userEvent.setup();
    renderInventory({ documents: [draftDocument] });

    await user.click(await screen.findByRole("button", { name: "Movimientos 1" }));
    expect(screen.getByRole("button", { name: "Publicar" })).toHaveClass("inventory-action-button");
    await user.click(screen.getByRole("button", { name: "Bodegas 1" }));
    expect(screen.getByRole("button", { name: "Archivar Bodega de obra" })).toHaveClass("inventory-action-button");
  });

  it("mantiene las tablas de inventario en tipografía de lectura", () => {
    expect(inventoryStyles).toMatch(/\.inventory-page table\s*\{[^}]*font-size:\s*16px;/);
  });
});
