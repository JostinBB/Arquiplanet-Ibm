import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApusPage } from "../src/modules/apus/ApusPage";
import { api, copyApusToProject, exportSelectedApus } from "../src/shared/api";
import type { Apu, Project } from "../src/shared/types";

vi.mock("../src/shared/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/shared/api")>();
  return { ...actual, copyApusToProject: vi.fn(), exportSelectedApus: vi.fn() };
});

const replanteo: Apu = {
  id: "apu-replanteo", display_number: 1, code: "APU-001", name: "Replanteo", description: null,
  output_unit_id: "unit-1", scope: "general", project_id: null, source_apu_id: null,
  classification: "preliminares", status: "published", archived_at: null,
  versions: [{
    id: "apu-version-traced", apu_id: "apu-replanteo", version_number: 2, status: "published",
    base_date: "2026-08-01", direct_cost_cents: 1000, category_subtotals_cents: { labor: 1000 },
    indirect_rate: "0.150000", indirect_cost_cents: 150, other_indirect_cents: 0, unit_price_cents: 1150,
    notes: null, change_reason: null, published_at: "2026-08-01T12:00:00Z", row_version: 3, components: [],
  }],
};
const draftReplanteo: Apu = {
  ...replanteo,
  status: "draft",
  versions: [{
    ...replanteo.versions![0],
    status: "draft",
    published_at: null,
    row_version: 1,
    components: [{
      id: "component-1", resource_id: "resource-1", resource_price_id: "price-1",
      input_quantity: "1.000000", consumption_coefficient: "1.000000",
      waste_rate: "0.000000", performance: null, sort_order: 1,
      unit_price_cents: 1000, subtotal_cents: 1000,
    }],
  }],
};
const project: Project = {
  id: "project-1", display_number: 1, code: "PRJ-001", name: "Casa Cuenca", description: null,
  country: "Ecuador", province: "Azuay", canton: "Cuenca", parish: null, address: null,
  currency: "USD", base_date: "2026-08-01", default_indirect_rate: "0.150000",
  default_tax_rate: "0.130000", status: "active", archived_at: null,
};
const sourceProject: Project = { ...project, id: "project-2", display_number: 2, code: "PRJ-002", name: "Edificio Centro" };
const outputUnit = { id: "unit-1", code: "m3", name: "Metro cúbico", symbol: "m³", dimension: "volume", display_precision: 3, archived_at: null };

function renderLibrary(source: Apu | (() => Apu) = replanteo) {
  const currentApu = () => typeof source === "function" ? source() : source;
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path.startsWith("/apus?")) return [currentApu()];
    if (path === `/apus/${currentApu().id}`) return currentApu();
    if (path === "/projects") return [project, sourceProject];
    if (path === "/units") return [outputUnit];
    if (path === "/resources") return [];
    return [];
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><ApusPage /></QueryClientProvider>);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.history.replaceState({}, "", "/");
});

describe("biblioteca de APUs", () => {
  it("habilita la selección del APU en la biblioteca al publicarlo", async () => {
    const user = userEvent.setup();
    let currentApu = draftReplanteo;
    const publishedVersion = {
      ...draftReplanteo.versions![0],
      status: "published",
      published_at: "2026-08-01T12:00:00Z",
      row_version: 2,
    };
    window.history.replaceState({}, "", `/apus?apu=${draftReplanteo.id}`);
    vi.spyOn(api, "post").mockImplementation(async () => {
      currentApu = { ...draftReplanteo, status: "published", versions: [publishedVersion] };
      return publishedVersion;
    });
    renderLibrary(() => currentApu);

    const checkbox = await screen.findByRole("checkbox", { name: /replanteo/i });
    expect(checkbox).toBeDisabled();
    await user.click(await screen.findByRole("button", { name: /publicar apu/i }));

    expect(checkbox).toBeEnabled();
  });

  it("copia solo los APUs marcados al proyecto elegido", async () => {
    const user = userEvent.setup();
    vi.mocked(copyApusToProject).mockResolvedValue([]);
    renderLibrary();

    await user.click(await screen.findByRole("checkbox", { name: /replanteo/i }));
    await screen.findByRole("option", { name: /Casa Cuenca/i });
    await user.selectOptions(screen.getByLabelText(/proyecto destino/i), project.id);
    await user.click(screen.getByRole("button", { name: /copiar 1 apu/i }));

    expect(copyApusToProject).toHaveBeenCalledWith({
      source_apu_ids: [replanteo.id],
      target_project_id: project.id,
    });
    expect(screen.getByRole("checkbox", { name: /replanteo/i })).not.toBeChecked();
  });

  it("exporta únicamente la selección actual", async () => {
    const user = userEvent.setup();
    vi.mocked(exportSelectedApus).mockResolvedValue(new Blob(["xlsx"]));
    renderLibrary();
    await user.click(await screen.findByRole("checkbox", { name: /replanteo/i }));
    await user.click(screen.getByRole("button", { name: /exportar 1 apu/i }));

    expect(exportSelectedApus).toHaveBeenCalledWith({ apu_ids: [replanteo.id] });
  });

  it("distingue el proyecto actual de otro proyecto de origen", async () => {
    const user = userEvent.setup();
    renderLibrary();

    await screen.findByRole("option", { name: /Casa Cuenca/i });
    await user.selectOptions(screen.getByLabelText(/proyecto destino/i), project.id);
    await user.click(screen.getByRole("button", { name: /^proyecto$/i }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(expect.stringContaining(`project_id=${project.id}`)));

    await user.click(screen.getByRole("button", { name: /otro proyecto/i }));
    await user.selectOptions(screen.getByLabelText(/proyecto de origen/i), sourceProject.id);
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(expect.stringContaining(`project_id=${sourceProject.id}`)));
  });

  it("incluye archivados al usar el filtro de estado archivado", async () => {
    const user = userEvent.setup();
    renderLibrary();
    await user.selectOptions(screen.getByLabelText("Estado"), "archived");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(expect.stringContaining("include_archived=true")));
  });

  it("abre el APU y la versión indicados por un enlace de trazabilidad", async () => {
    window.history.replaceState({}, "", `/apus?apu=${replanteo.id}&version=apu-version-traced`);
    renderLibrary();

    expect(await screen.findByText("APU 01 · Versión 2")).toBeInTheDocument();
    expect(screen.queryByText("APU-001")).not.toBeInTheDocument();
    expect(screen.getByTestId("apu-unit-price")).toHaveTextContent("$11,50");
  });

  it("crea un APU clasificado sin solicitar código", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockReturnValue(new Promise(() => undefined));
    renderLibrary();

    await user.click(screen.getByRole("button", { name: /nuevo apu/i }));
    expect(screen.queryByLabelText(/^código$/i)).not.toBeInTheDocument();
    const createForm = screen.getByRole("heading", { name: /crear análisis/i }).closest("form");
    expect(createForm).not.toBeNull();
    await user.type(within(createForm!).getByLabelText("Nombre"), "Excavación manual");
    await user.selectOptions(within(createForm!).getByLabelText("Clasificación"), "preliminares");
    await user.selectOptions(within(createForm!).getByLabelText(/unidad de salida/i), outputUnit.id);
    await user.click(screen.getByRole("button", { name: /crear borrador/i }));

    expect(post).toHaveBeenCalledWith("/apus", expect.objectContaining({
      name: "Excavación manual",
      classification: "preliminares",
      scope: "general",
      project_id: null,
    }));
    expect(post.mock.calls[0][1]).not.toHaveProperty("code");
  });
});
