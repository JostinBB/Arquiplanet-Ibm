import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectFilesPage } from "../src/modules/documents/ProjectFilesPage";
import { ProjectDashboard } from "../src/modules/projects/ProjectDashboard";
import {
  createProjectDocumentFolder,
  getProjectDocumentCategories,
  getProjectDocumentFolders,
  getProjectDocumentItems,
  uploadProjectDocument,
} from "../src/modules/documents/documentApi";
import { api } from "../src/shared/api";
import type {
  DocumentCategory,
  DocumentItem,
  DocumentItemPage,
  Project,
  ProjectDashboardRead,
  ProjectDocument,
  ProjectFolder,
} from "../src/shared/types";

vi.mock("../src/modules/documents/documentApi", () => ({
  createProjectDocumentFolder: vi.fn(),
  downloadProjectDocument: vi.fn(),
  getProjectDocumentCategories: vi.fn(),
  getProjectDocumentFolders: vi.fn(),
  getProjectDocumentItems: vi.fn(),
  previewProjectDocumentRevision: vi.fn(),
  uploadProjectDocument: vi.fn(),
}));

const project: Project = {
  id: "obra-1",
  display_number: 7,
  code: "PRJ-0007",
  name: "Centro barrial El Vergel",
  description: "Equipamiento comunitario",
  country: "Ecuador",
  province: "Azuay",
  canton: "Cuenca",
  parish: "El Vecino",
  address: null,
  currency: "USD",
  base_date: "2026-08-10",
  default_indirect_rate: "0.000000",
  default_tax_rate: "0.130000",
  status: "draft",
  archived_at: null,
};

const categories: DocumentCategory[] = [{
  id: "categoria-cad",
  key: "cad",
  name: "Planos CAD",
  description: "Planos y detalles técnicos",
  sort_order: 10,
  folder_count: 0,
  document_count: 0,
}];

const emptyPage: DocumentItemPage = {
  items: [],
  total: 0,
  limit: 50,
  offset: 0,
  storage: { used_bytes: 0, document_count: 0, deleted_count: 0 },
};

function documentItem(id: string, title: string, previewKind: "pdf" | "image" | "text" | null): DocumentItem {
  const document: ProjectDocument = {
    id,
    project_id: "obra-1",
    category_id: categories[0].id,
    folder_id: null,
    title,
    description: "Documento técnico de la obra",
    deleted_at: null,
    purge_after: null,
    row_version: 1,
    created_at: "2026-08-10T14:00:00Z",
    updated_at: "2026-08-10T14:00:00Z",
    category: categories[0],
    current_revision: {
      id: `${id}-revision-1`,
      revision_number: 1,
      original_filename: title,
      safe_extension: title.split(".").at(-1) ?? "",
      media_type: previewKind === "pdf" ? "application/pdf" : "application/octet-stream",
      size_bytes: 245_760,
      sha256: "a".repeat(64),
      note: null,
      uploaded_by: "arquitectura@arquiplanet.ec",
      created_at: "2026-08-10T14:00:00Z",
      preview_kind: previewKind,
    },
    revision_count: 1,
    tags: [],
  };
  return { kind: "document", folder: null, document };
}

function folderItem(folder: ProjectFolder): DocumentItem {
  return { kind: "folder", folder, document: null };
}

function renderFilesPage(projectId = "obra-1") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ProjectFilesPage projectId={projectId} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

function renderDashboard() {
  const dashboard: ProjectDashboardRead = {
    project_id: "obra-1",
    as_of: "2026-08-10",
    budget_total_cents: null,
    physical_progress_percent: null,
    economic_progress_percent: null,
    planned_start: null,
    forecast_finish: null,
    delay_days: null,
    upcoming_activities: [],
    alerts: [],
    warning_codes: [],
  };
  vi.mocked(api.get).mockImplementation(async (path) => {
    if (path === "/projects/obra-1") return project;
    if (path.startsWith("/projects/obra-1/dashboard")) return dashboard;
    throw new Error(`Ruta inesperada: ${path}`);
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ProjectDashboard projectId="obra-1" />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.spyOn(api, "get").mockImplementation(async (path) => {
    if (path === "/projects/obra-1?include_archived=true") return project;
    throw new Error(`Ruta inesperada: ${path}`);
  });
  vi.mocked(getProjectDocumentCategories).mockResolvedValue(categories);
  vi.mocked(getProjectDocumentFolders).mockResolvedValue([]);
  vi.mocked(getProjectDocumentItems).mockResolvedValue(emptyPage);
  vi.mocked(uploadProjectDocument).mockResolvedValue({ canceled: true });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.clearAllMocks();
  window.localStorage.clear();
});

describe("bóveda documental de la obra", () => {
  it("carga proyecto, categorías, carpetas e items del ID de la ruta", async () => {
    renderFilesPage();

    expect(await screen.findByRole("heading", { name: "Archivos de la obra" })).toBeInTheDocument();
    expect(screen.getByText("Centro barrial El Vergel")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Aún no hay archivos aquí" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Subir archivos" })).not.toHaveLength(0);
    expect(screen.getAllByRole("button", { name: "Crear carpeta" })).not.toHaveLength(0);

    expect(api.get).toHaveBeenCalledWith("/projects/obra-1?include_archived=true");
    expect(getProjectDocumentCategories).toHaveBeenCalledWith("obra-1");
    expect(getProjectDocumentFolders).toHaveBeenCalledWith("obra-1", "categoria-cad", null, false);
    expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
      categoryId: "categoria-cad",
      folderId: null,
    }));
  });

  it("enlaza el módulo 05 Archivos desde el tablero de la obra", async () => {
    renderDashboard();

    expect(await screen.findByRole("link", { name: "05 Archivos" })).toHaveAttribute(
      "href",
      "/projects/obra-1/files",
    );
  });

  it("activa la zona de drop y encola varios archivos con progreso individual", async () => {
    vi.mocked(uploadProjectDocument).mockImplementation((input) => {
      input.onProgress?.({ loaded: 5, total: 10, percent: 50 });
      return new Promise(() => undefined);
    });
    renderFilesPage();
    await screen.findByRole("heading", { name: "Aún no hay archivos aquí" });
    const dropzone = screen.getByRole("main", { name: "Zona de carga" });

    fireEvent.dragEnter(dropzone, { dataTransfer: { types: ["Files"] } });
    expect(screen.getByText("Suelta los archivos para cargarlos")).toBeInTheDocument();

    const plano = new File(["plano"], "plano-estructural.dwg", { type: "application/acad" });
    const memoria = new File(["memoria"], "memoria.pdf", { type: "application/pdf" });
    fireEvent.drop(dropzone, { dataTransfer: { files: [plano, memoria], types: ["Files"] } });

    expect(await screen.findByText("plano-estructural.dwg")).toBeInTheDocument();
    expect(screen.getByText("memoria.pdf")).toBeInTheDocument();
    expect(screen.getAllByRole("progressbar").map((bar) => bar.getAttribute("aria-valuenow"))).toEqual(["50", "50"]);
    expect(screen.getAllByRole("button", { name: /Cancelar carga de/ })).toHaveLength(2);
    await waitFor(() => expect(uploadProjectDocument).toHaveBeenCalledTimes(2));
  });

  it("consulta y agrega todas las categorías cuando Todo está activo", async () => {
    const reportsCategory: DocumentCategory = {
      ...categories[0],
      id: "categoria-informes",
      key: "reports",
      name: "Informes",
      sort_order: 20,
    };
    vi.mocked(getProjectDocumentCategories).mockResolvedValue([...categories, reportsCategory]);
    renderFilesPage();

    await waitFor(() => {
      expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
        categoryId: "categoria-cad",
      }));
      expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
        categoryId: "categoria-informes",
      }));
      expect(getProjectDocumentFolders).toHaveBeenCalledWith("obra-1", "categoria-cad", null, false);
      expect(getProjectDocumentFolders).toHaveBeenCalledWith("obra-1", "categoria-informes", null, false);
    });
  });

  it("cambia entre lista y cuadrícula y guarda solo esa preferencia local", async () => {
    renderFilesPage();
    await screen.findByRole("heading", { name: "Aún no hay archivos aquí" });

    const listButton = screen.getByRole("button", { name: "Vista de lista" });
    const gridButton = screen.getByRole("button", { name: "Vista de cuadrícula" });
    expect(listButton).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(gridButton);

    expect(gridButton).toHaveAttribute("aria-pressed", "true");
    expect(window.localStorage.getItem("arquiplanet.documents.view")).toBe("grid");
  });

  it("abre detalles y ofrece vista previa solo para formatos compatibles", async () => {
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage,
      total: 2,
      items: [
        documentItem("documento-rvt", "modelo-general.rvt", null),
        documentItem("documento-pdf", "memoria-estructural.pdf", "pdf"),
      ],
    });
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Seleccionar modelo-general.rvt" }));
    const details = screen.getByRole("complementary", { name: "Detalles del elemento" });
    expect(details).toHaveTextContent("modelo-general.rvt");
    expect(screen.getByRole("button", { name: "Descargar modelo-general.rvt" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Vista previa de modelo-general.rvt" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Seleccionar memoria-estructural.pdf" }));
    expect(details).toHaveTextContent("memoria-estructural.pdf");
    expect(screen.getByRole("button", { name: "Vista previa de memoria-estructural.pdf" })).toBeInTheDocument();
  });

  it("entra a una carpeta con doble clic y conserva el proyecto y la categoría", async () => {
    const folder: ProjectFolder = {
      id: "carpeta-planos",
      project_id: "obra-1",
      category_id: "categoria-cad",
      parent_id: null,
      name: "Planos aprobados",
      deleted_at: null,
      purge_after: null,
      row_version: 1,
      created_at: "2026-08-10T12:00:00Z",
      updated_at: "2026-08-10T12:00:00Z",
    };
    vi.mocked(getProjectDocumentFolders).mockResolvedValue([folder]);
    vi.mocked(getProjectDocumentItems).mockImplementation(async (_projectId, input) => ({
      ...emptyPage,
      items: input.folderId ? [] : [folderItem(folder)],
      total: input.folderId ? 0 : 1,
    }));
    renderFilesPage();

    fireEvent.doubleClick(await screen.findByRole("button", { name: "Seleccionar Planos aprobados" }));

    await waitFor(() => expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
      categoryId: "categoria-cad",
      folderId: "carpeta-planos",
    })));
    expect(await screen.findByRole("button", { name: "Volver a raíz" })).toBeInTheDocument();
  });

  it("actualiza la consulta por búsqueda y categoría sin perder la obra", async () => {
    const reportsCategory: DocumentCategory = {
      ...categories[0],
      id: "categoria-informes",
      key: "reports",
      name: "Informes",
      sort_order: 20,
    };
    vi.mocked(getProjectDocumentCategories).mockResolvedValue([...categories, reportsCategory]);
    renderFilesPage();
    const search = await screen.findByRole("searchbox", { name: "Buscar archivos" });

    fireEvent.change(search, { target: { value: "estructura" } });
    await waitFor(() => expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
      query: "estructura",
    })));

    fireEvent.click(screen.getByRole("button", { name: /^Informes/ }));
    await waitFor(() => expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({
      categoryId: "categoria-informes",
      query: "estructura",
    })));
    expect(window.localStorage.length).toBe(0);
  });

  it("muestra solo lectura y oculta mutaciones cuando la obra está archivada", async () => {
    const archivedProject: Project = { ...project, status: "archived", archived_at: "2026-08-10T18:00:00Z" };
    vi.mocked(api.get).mockImplementation(async (path) => {
      if (path === "/projects/obra-1?include_archived=true") return archivedProject;
      throw new Error(`Ruta inesperada: ${path}`);
    });
    renderFilesPage();

    expect(await screen.findByText("Obra archivada · Solo lectura")).toHaveAttribute("role", "status");
    expect(screen.queryByRole("button", { name: "Subir archivos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Crear carpeta" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Elegir archivos para subir")).not.toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Buscar archivos" })).toBeInTheDocument();
  });

  it("crea una carpeta en el contexto documental actual", async () => {
    const createdFolder: ProjectFolder = {
      id: "carpeta-entregables",
      project_id: "obra-1",
      category_id: "categoria-cad",
      parent_id: null,
      name: "Entregables",
      deleted_at: null,
      purge_after: null,
      row_version: 1,
      created_at: "2026-08-10T18:00:00Z",
      updated_at: "2026-08-10T18:00:00Z",
    };
    vi.mocked(createProjectDocumentFolder).mockResolvedValue(createdFolder);
    renderFilesPage();
    await screen.findByRole("heading", { name: "Aún no hay archivos aquí" });

    fireEvent.click(screen.getAllByRole("button", { name: "Crear carpeta" })[0]);
    const input = screen.getByRole("textbox", { name: "Nombre de la carpeta" });
    fireEvent.change(input, { target: { value: "Entregables" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar carpeta" }));

    await waitFor(() => expect(createProjectDocumentFolder).toHaveBeenCalledWith("obra-1", {
      category_id: "categoria-cad",
      parent_id: null,
      name: "Entregables",
    }));
  });
});
