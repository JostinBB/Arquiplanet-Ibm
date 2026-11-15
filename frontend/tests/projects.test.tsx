import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ProjectsPage } from "../src/modules/projects/ProjectsPage";
import { api } from "../src/shared/api";
import type { Project } from "../src/shared/types";


const project: Project = {
  id: "project-1", display_number: 1, code: "PRJ-0001", name: "Casa Cuenca",
  description: "Vivienda unifamiliar", country: "Ecuador", province: "Azuay", canton: "Cuenca",
  parish: null, address: null, currency: "USD", base_date: "2026-08-02",
  default_indirect_rate: "0.120000", default_tax_rate: "0.130000", status: "draft", archived_at: null,
};
const paccha = {
  id: "paccha", official_code: "010160", name: "Paccha", parish_type: "rural",
  canton_id: "cuenca", canton: "Cuenca", province: "Azuay", country: "Ecuador",
  label: "Paccha — Cuenca — Azuay — Ecuador", is_active: true,
};
const existingClient = {
  id: "client-1", display_number: 1, name: "María Vega", client_type: "person" as const,
  identification: null, email: null, phone: null, address: null, notes: null, archived_at: null,
};
const projectType = { id: "type-1", key: "vivienda", name: "Vivienda", sort_order: 1 };

function renderProjects(projects: Project[] = [project]) {
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/projects") return projects;
    if (path === "/clients") return [existingClient];
    if (path === "/locations/default") return paccha;
    if (path === "/project-types") return [projectType];
    if (path.startsWith("/project-templates")) return [];
    return [];
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<MemoryRouter><QueryClientProvider client={queryClient}><ProjectsPage /></QueryClientProvider></MemoryRouter>);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe("proyectos simples", () => {
  it("muestra la numeración humana y nunca el código interno", async () => {
    renderProjects();
    expect(await screen.findByLabelText("Proyecto 01")).toBeInTheDocument();
    expect(screen.getByText("Casa Cuenca")).toBeInTheDocument();
    expect(screen.queryByText("PRJ-0001")).not.toBeInTheDocument();
  });

  it("abre con Paccha por defecto y nunca pide un código interno", async () => {
    const user = userEvent.setup();
    renderProjects([]);

    await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
    expect(screen.queryByLabelText(/código/i)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa nueva");
    await user.type(screen.getByLabelText("Arquitecto o responsable"), "Arq. Jostin");
    await user.selectOptions(screen.getByLabelText("Cliente existente"), existingClient.id);
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByLabelText("Ubicación")).toHaveValue(paccha.label);
  });

  it("confirma antes de borrar un proyecto", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const remove = vi.spyOn(api, "delete").mockResolvedValue(undefined);
    renderProjects();

    await user.click(await screen.findByRole("button", { name: "Eliminar Casa Cuenca" }));

    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() => expect(remove).toHaveBeenCalledWith("/projects/project-1"));
  });
});
