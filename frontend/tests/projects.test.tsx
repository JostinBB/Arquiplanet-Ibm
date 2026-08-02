import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ProjectsPage } from "../src/modules/projects/ProjectsPage";
import { api } from "../src/shared/api";
import type { Canton, Project } from "../src/shared/types";


const cantons: Canton[] = [
  { id: "cuenca", province_id: "azuay", name: "Cuenca" },
  { id: "gualaceo", province_id: "azuay", name: "Gualaceo" },
];
const project: Project = {
  id: "project-1", display_number: 1, code: "PRJ-0001", name: "Casa Cuenca",
  description: "Vivienda unifamiliar", country: "Ecuador", province: "Azuay", canton: "Cuenca",
  parish: null, address: null, currency: "USD", base_date: "2026-08-02",
  default_indirect_rate: "0.120000", default_tax_rate: "0.130000", status: "draft", archived_at: null,
};

function renderProjects(projects: Project[] = [project]) {
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/projects") return projects;
    if (path === "/locations/cantons?province=Azuay") return cantons;
    if (path.startsWith("/locations/cantons/") && path.endsWith("/parishes")) return [];
    return [];
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><ProjectsPage /></QueryClientProvider>);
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

  it("crea con Cuenca por defecto, sin pedir código y recuerda el cantón", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue(project);
    renderProjects([]);

    await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
    expect(screen.queryByLabelText(/código/i)).not.toBeInTheDocument();
    expect(await screen.findByLabelText("Ciudad o cantón")).toHaveValue("cuenca");
    await user.clear(screen.getByLabelText("Nombre del proyecto"));
    await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa nueva");
    await user.selectOptions(screen.getByLabelText("Ciudad o cantón"), "gualaceo");
    await user.click(screen.getByRole("button", { name: "Crear proyecto" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/projects", expect.objectContaining({
      name: "Casa nueva", canton_id: "gualaceo",
    })));
    expect(post.mock.calls[0][1]).not.toHaveProperty("code");
    expect(window.localStorage.getItem("arquiplanet:last-canton-id")).toBe("gualaceo");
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
