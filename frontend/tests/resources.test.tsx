import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PriceForm } from "../src/modules/resources/PricesPanel";
import { ResourcesPage } from "../src/modules/resources/ResourcesPage";
import { api } from "../src/shared/api";
import { normalizeDecimal, parseUsdCents, todayIso } from "../src/shared/format";
import type { Canton, Resource, Unit } from "../src/shared/types";

const kilogram: Unit = { id: "unit-kg", code: "kg", name: "Kilogramo", symbol: "kg", dimension: "mass", display_precision: 3, archived_at: null };
const units: Unit[] = [kilogram];
const cantons: Canton[] = [
  { id: "canton-cuenca", province_id: "province-azuay", name: "Cuenca" },
  { id: "canton-gualaceo", province_id: "province-azuay", name: "Gualaceo" },
];
const resources: Resource[] = [
  { id: "resource-cement", display_number: 1, code: "MAT-0001", name: "Cemento", category: "material", inventory_policy: "stockable", unit_id: kilogram.id, description: null, classification_code: null, archived_at: null },
  { id: "resource-mason", display_number: 2, code: "LAB-0001", name: "Albañil", category: "labor", inventory_policy: "non_stock", unit_id: kilogram.id, description: null, classification_code: null, archived_at: null },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderResourcesPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/resources") return Promise.resolve(resources);
    if (path === "/units") return Promise.resolve(units);
    return Promise.resolve([]);
  });
  return render(<QueryClientProvider client={queryClient}><ResourcesPage /></QueryClientProvider>);
}

function renderPriceForm(onSaved = () => undefined) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/locations/cantons?province=Azuay") return Promise.resolve(cantons);
    return Promise.resolve([]);
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <PriceForm resourceId="resource-1" unitSymbol="kg" onSaved={onSaved} />
    </QueryClientProvider>,
  );
}

describe("precios exactos", () => {
  it("crea un recurso por kilogramo sin solicitar un código", async () => {
    const user = userEvent.setup();
    renderResourcesPage();

    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));

    expect(screen.queryByLabelText(/^código$/i)).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /uso en almac/i })).toHaveValue("stockable");
    await user.selectOptions(screen.getByLabelText(/unidad/i), kilogram.id);
    expect(screen.getByText("El precio corresponde a 1 kg.")).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("conserva el uso de almacén elegido al cambiar la categoría", async () => {
    const user = userEvent.setup();
    renderResourcesPage();

    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));
    await user.selectOptions(screen.getByRole("combobox", { name: /uso en almac/i }), "returnable");
    await user.selectOptions(screen.getByRole("combobox", { name: "Categoría" }), "labor");

    expect(screen.getByRole("combobox", { name: /uso en almac/i })).toHaveValue("returnable");
  });

  it("reinicia la propuesta de almacén al abrir un recurso nuevo", async () => {
    const user = userEvent.setup();
    renderResourcesPage();

    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Categoría" }), "labor");
    await user.selectOptions(screen.getByRole("combobox", { name: /uso en almac/i }), "returnable");
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));

    expect(screen.getByRole("combobox", { name: "Categoría" })).toHaveValue("material");
    expect(screen.getByRole("combobox", { name: /uso en almac/i })).toHaveValue("stockable");
  });

  it("limpia el error anterior al volver a abrir el formulario", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "post").mockRejectedValue(new Error("No se pudo guardar el recurso."));
    renderResourcesPage();

    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));
    await user.type(screen.getByRole("textbox", { name: "Nombre" }), "Arena lavada");
    await user.selectOptions(screen.getByRole("combobox", { name: "Unidad" }), kilogram.id);
    await user.click(screen.getByRole("button", { name: "Guardar recurso" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo guardar");

    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("filtra los recursos por categoría de precio", async () => {
    const user = userEvent.setup();
    renderResourcesPage();

    await user.click(screen.getByRole("button", { name: /materiales/i }));

    expect(await screen.findByText("Cemento")).toBeInTheDocument();
    expect(screen.queryByText("MAT-0001")).not.toBeInTheDocument();
    expect(screen.queryByText("Albañil")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /materiales 1/i })).toHaveAttribute("aria-pressed", "true");
    vi.restoreAllMocks();
  });

  it("muestra la vista previa de centavos exactos sin usar float", async () => {
    const user = userEvent.setup();
    renderPriceForm();

    await user.type(screen.getByLabelText("Precio USD"), "1.250,07");

    expect(screen.getByText("Se guardará como 125007 centavos.")).toBeInTheDocument();
  });

  it("convierte moneda ecuatoriana a centavos sin float", () => {
    expect(parseUsdCents("10,25")).toBe(1025);
    expect(parseUsdCents("1.250,07")).toBe(125007);
  });

  it("usa la fecha civil local aunque UTC ya sea el día siguiente", () => {
    expect(todayIso(new Date(2026, 6, 31, 23, 30))).toBe("2026-07-31");
  });

  it("normaliza cantidades tecnicas con coma sin usar aritmetica flotante", () => {
    expect(normalizeDecimal(" 1,250000 ")).toBe("1.250000");
    expect(normalizeDecimal("0.125")).toBe("0.125");
    expect(() => normalizeDecimal("1,2345678")).toThrow("hasta 6 decimales");
  });

  it("envía 1025 centavos para un precio visible de 10,25", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ id: "price-1" });
    renderPriceForm();

    expect(await screen.findByRole("option", { name: "Cuenca" })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Ciudad o cantón"), "canton-gualaceo");

    await user.type(screen.getByLabelText("Precio USD"), "10,25");
    await user.type(screen.getByLabelText("Fuente"), "Ferretería Cuenca");
    await user.click(screen.getByRole("button", { name: "Guardar precio" }));

    expect(post).toHaveBeenCalledWith(
      "/resources/resource-1/prices",
      expect.objectContaining({
        amount_cents: 1025,
        source: "Ferretería Cuenca",
        canton_id: "canton-gualaceo",
      }),
    );
    expect(post.mock.calls[0]?.[1]).not.toHaveProperty("country");
    expect(post.mock.calls[0]?.[1]).not.toHaveProperty("province");
    expect(post.mock.calls[0]?.[1]).not.toHaveProperty("canton");
    post.mockRestore();
  });
});
