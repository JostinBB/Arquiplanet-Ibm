import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";

import { ProjectsPage } from "../src/modules/projects/ProjectsPage";
import { ApiError, api } from "../src/shared/api";


const projectType = {
  id: "type-vivienda",
  key: "vivienda",
  name: "Vivienda",
  sort_order: 1,
};
const paccha = {
  id: "parish-paccha",
  official_code: "010160",
  name: "Paccha",
  parish_type: "rural",
  label: "Paccha — Cuenca — Azuay — Ecuador",
  canton_id: "canton-cuenca",
  canton: "Cuenca",
  province: "Azuay",
  country: "Ecuador",
  is_active: true,
};
const template = {
  id: "template-vivienda-basica",
  key: "vivienda_basica",
  name: "Vivienda básica",
  description: "Estructura inicial",
  project_type_id: projectType.id,
  is_system: true,
  sections: [{
    id: "section-1",
    work_classification_id: "classification-preliminares",
    classification_key: "preliminares",
    name: "OBRAS PRELIMINARES",
    sort_order: 1,
  }],
};

function renderProjects(onboardingError?: Error) {
  const get = vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/projects") return [];
    if (path === "/clients") return [];
    if (path === "/locations/default") return paccha;
    if (path.startsWith("/locations/search")) return [paccha];
    if (path === "/project-types") return [projectType];
    if (path.startsWith("/project-templates")) return [template];
    throw new Error(`Ruta GET inesperada: ${path}`);
  });
  const post = vi.spyOn(api, "post").mockImplementation(async (path) => {
    if (path !== "/projects/onboard") throw new Error(`Ruta POST inesperada: ${path}`);
    if (onboardingError) throw onboardingError;
    return {
      project: { id: "project-1", display_number: 1, name: "Casa Paccha" },
      default_calendar_id: "calendar-1",
      initial_budget_id: "budget-1",
      applied_template_id: template.id,
    };
  });
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return {
    get,
    post,
    ...render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <ProjectsPage />
        </QueryClientProvider>
      </MemoryRouter>,
    ),
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

it("crea una obra desde Paccha con cliente nuevo y plantilla", async () => {
  const user = userEvent.setup();
  const { post } = renderProjects();

  await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
  await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa Paccha");
  await user.type(screen.getByLabelText("Arquitecto o responsable"), "Arq. Jostin");
  await user.click(screen.getByRole("button", { name: "Crear cliente" }));
  await user.type(screen.getByLabelText("Nombre del cliente"), "María Vega");
  await user.click(screen.getByRole("button", { name: "Usar este cliente" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));

  expect(await screen.findByLabelText("Ubicación")).toHaveValue(paccha.label);
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.selectOptions(screen.getByLabelText("Tipo de proyecto"), projectType.id);
  await user.type(screen.getByLabelText("Área aproximada"), "120");
  await user.type(screen.getByLabelText("Número de plantas"), "1");
  await user.click(screen.getByRole("button", { name: "Continuar" }));

  await user.click(await screen.findByRole("radio", { name: "Vivienda básica" }));
  await user.click(screen.getByRole("button", { name: "Revisar proyecto" }));
  await user.click(screen.getByRole("button", { name: "Crear proyecto" }));

  await waitFor(() => expect(post).toHaveBeenCalledWith(
    "/projects/onboard",
    expect.objectContaining({
      template_id: template.id,
      parish_id: paccha.id,
      new_client: expect.objectContaining({ name: "María Vega" }),
    }),
  ));
  expect(window.localStorage.getItem("arquiplanet:last-project-location")).toContain("parish-paccha");
  expect(window.localStorage.getItem("arquiplanet:last-canton-id")).toBe("canton-cuenca");
});

it("conserva el borrador completo cuando la API falla", async () => {
  const user = userEvent.setup();
  renderProjects(new ApiError("Sin conexión", 503));

  await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
  await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa Paccha");
  await user.type(screen.getByLabelText("Arquitecto o responsable"), "Arq. Jostin");
  await user.click(screen.getByRole("button", { name: "Crear cliente" }));
  await user.type(screen.getByLabelText("Nombre del cliente"), "María Vega");
  await user.click(screen.getByRole("button", { name: "Usar este cliente" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.selectOptions(screen.getByLabelText("Tipo de proyecto"), projectType.id);
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.click(await screen.findByRole("radio", { name: "Sin plantilla" }));
  await user.click(screen.getByRole("button", { name: "Revisar proyecto" }));
  await user.click(screen.getByRole("button", { name: "Crear proyecto" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Sin conexión");
  await user.click(screen.getByRole("button", { name: "Volver a datos del proyecto" }));
  expect(screen.getByLabelText("Nombre del proyecto")).toHaveValue("Casa Paccha");
  expect(screen.getByLabelText("Arquitecto o responsable")).toHaveValue("Arq. Jostin");
});
