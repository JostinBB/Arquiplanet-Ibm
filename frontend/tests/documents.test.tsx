import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectFilesPage } from "../src/modules/documents/ProjectFilesPage";
import { ProjectDashboard } from "../src/modules/projects/ProjectDashboard";
import {
  bulkMoveProjectDocuments,
  createProjectDocumentFolder,
  downloadAllProjectDocuments,
  downloadProjectDocumentRevision,
  downloadProjectDocumentSelection,
  getProjectDocument,
  getProjectDocumentCategories,
  getProjectDocumentFolders,
  getProjectDocumentItems,
  getProjectDocumentRevisions,
  getProjectDocumentTrash,
  previewProjectDocumentRevision,
  purgeProjectDocumentTrashItem,
  restoreProjectDocuments,
  trashProjectDocuments,
  updateProjectDocument,
  uploadProjectDocumentRevision,
  uploadProjectDocument,
} from "../src/modules/documents/documentApi";
import { triggerDocumentDownload } from "../src/modules/documents/documentDownload";
import { ApiError, api } from "../src/shared/api";
import type {
  DocumentCategory,
  DocumentItem,
  DocumentItemPage,
  DocumentRevision,
  DocumentTrashPage,
  Project,
  ProjectDashboardRead,
  ProjectDocument,
  ProjectFolder,
} from "../src/shared/types";

vi.mock("../src/modules/documents/documentApi", () => ({
  bulkMoveProjectDocuments: vi.fn(),
  createProjectDocumentFolder: vi.fn(),
  downloadAllProjectDocuments: vi.fn(),
  downloadProjectDocument: vi.fn(),
  downloadProjectDocumentRevision: vi.fn(),
  downloadProjectDocumentSelection: vi.fn(),
  getProjectDocumentCategories: vi.fn(),
  getProjectDocument: vi.fn(),
  getProjectDocumentFolders: vi.fn(),
  getProjectDocumentItems: vi.fn(),
  getProjectDocumentRevisions: vi.fn(),
  getProjectDocumentTrash: vi.fn(),
  previewProjectDocumentRevision: vi.fn(),
  purgeProjectDocumentTrashItem: vi.fn(),
  restoreProjectDocuments: vi.fn(),
  trashProjectDocuments: vi.fn(),
  updateProjectDocument: vi.fn(),
  uploadProjectDocument: vi.fn(),
  uploadProjectDocumentRevision: vi.fn(),
}));

vi.mock("../src/modules/documents/documentDownload", () => ({
  triggerDocumentDownload: vi.fn(),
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
  vi.mocked(getProjectDocument).mockImplementation(async (_projectId, documentId) => {
    const title = documentId === "documento-rvt" ? "modelo-general.rvt" : "memoria-estructural.pdf";
    return documentItem(documentId, title, documentId === "documento-rvt" ? null : "pdf").document!;
  });
  vi.mocked(getProjectDocumentRevisions).mockResolvedValue([]);
  vi.mocked(getProjectDocumentTrash).mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
  vi.mocked(uploadProjectDocument).mockResolvedValue({ canceled: true });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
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
    expect(getProjectDocumentFolders).not.toHaveBeenCalled();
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
    fireEvent.click(screen.getByRole("button", { name: /^Planos CAD/ }));
    const dropzone = await screen.findByRole("main", { name: "Zona de carga" });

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

  it("reintenta una carga en su categoria y carpeta originales aunque cambie la navegacion", async () => {
    const reportsCategory: DocumentCategory = {
      ...categories[0], id: "categoria-informes", key: "reports", name: "Informes", sort_order: 20,
    };
    vi.mocked(getProjectDocumentCategories).mockResolvedValue([...categories, reportsCategory]);
    vi.mocked(uploadProjectDocument)
      .mockRejectedValueOnce(new Error("Corte de red"))
      .mockResolvedValueOnce({ canceled: true });
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });

    fireEvent.click(screen.getByRole("button", { name: /^Planos CAD/ }));
    const file = new File(["plano"], "plano.dwg", { type: "application/acad" });
    fireEvent.change(screen.getByLabelText("Elegir archivos para subir"), { target: { files: [file] } });
    const retry = await screen.findByRole("button", { name: "Reintentar carga de plano.dwg" });
    fireEvent.click(screen.getByRole("button", { name: /^Informes/ }));
    fireEvent.click(retry);

    await waitFor(() => expect(uploadProjectDocument).toHaveBeenLastCalledWith(expect.objectContaining({
      projectId: "obra-1",
      categoryId: "categoria-cad",
      folderId: null,
      file,
    })));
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
      expect(getProjectDocumentItems).toHaveBeenCalledTimes(2);
      expect(getProjectDocumentFolders).not.toHaveBeenCalled();
    });
  });

  it("mantiene el dialogo modal, atrapa el foco y lo devuelve al disparador con Escape", async () => {
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });
    const trigger = screen.getByRole("button", { name: "Descargar toda la obra" });
    trigger.focus();

    fireEvent.click(trigger);

    const dialog = screen.getByRole("dialog", { name: "Descargar toda la obra" });
    const history = within(dialog).getByRole("checkbox", { name: /historial de revisiones/i });
    const submit = within(dialog).getByRole("button", { name: "Preparar descarga" });
    expect(document.querySelector(".documents-page")).toHaveAttribute("inert");
    expect(history).toHaveFocus();

    submit.focus();
    fireEvent.keyDown(dialog, { key: "Tab" });
    expect(history).toHaveFocus();
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });
    expect(submit).toHaveFocus();

    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Descargar toda la obra" })).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("mantiene los errores de descarga dentro de su dialogo", async () => {
    vi.mocked(downloadAllProjectDocuments).mockRejectedValue(new Error("No hay espacio para preparar el ZIP"));
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });

    fireEvent.click(screen.getByRole("button", { name: "Descargar toda la obra" }));
    const dialog = screen.getByRole("dialog", { name: "Descargar toda la obra" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preparar descarga" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("No hay espacio para preparar el ZIP");
  });

  it("diferencia un error de papelera del estado vacio y permite reintentar", async () => {
    vi.mocked(getProjectDocumentTrash).mockRejectedValue(new Error("Papelera temporalmente no disponible"));
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });

    fireEvent.click(screen.getByRole("button", { name: "Papelera" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Papelera temporalmente no disponible");
    expect(screen.queryByRole("heading", { name: /papelera.*vac/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar papelera" }));
    await waitFor(() => expect(getProjectDocumentTrash).toHaveBeenCalledTimes(2));
  });

  it("carga paginas adicionales de documentos mas alla de 50", async () => {
    vi.mocked(getProjectDocumentItems).mockImplementation(async (_projectId, input) => ({
      ...emptyPage,
      total: 51,
      offset: input.offset ?? 0,
      items: input.offset === 50
        ? [documentItem("documento-51", "plano-51.pdf", "pdf")]
        : [documentItem("documento-1", "plano-01.pdf", "pdf")],
    }));
    renderFilesPage();

    expect(await screen.findByRole("button", { name: "Abrir detalles de plano-01.pdf" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cargar mas documentos" }));

    expect(await screen.findByRole("button", { name: "Abrir detalles de plano-51.pdf" })).toBeInTheDocument();
    expect(getProjectDocumentItems).toHaveBeenCalledWith("obra-1", expect.objectContaining({ offset: 50 }));
  });

  it("pagina la papelera y conserva los elementos ya cargados", async () => {
    const first = documentItem("documento-1", "memoria-01.pdf", "pdf").document!;
    const last = documentItem("documento-51", "memoria-51.pdf", "pdf").document!;
    vi.mocked(getProjectDocumentTrash).mockImplementation(async (_projectId, pagination) => ({
      items: [{ kind: "document", folder: null, document: pagination?.offset === 50 ? last : first }],
      total: 51,
      limit: 50,
      offset: pagination?.offset ?? 0,
    }));
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });
    fireEvent.click(screen.getByRole("button", { name: "Papelera" }));

    expect(await screen.findByRole("heading", { name: "memoria-01.pdf" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cargar mas de la papelera" }));

    expect(await screen.findByRole("heading", { name: "memoria-51.pdf" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "memoria-01.pdf" })).toBeInTheDocument();
  });

  it("exige una categoria explicita al subir desde Todo", async () => {
    vi.mocked(uploadProjectDocument).mockImplementation(() => new Promise(() => undefined));
    renderFilesPage();
    await screen.findByRole("heading", { name: /no hay archivos/i });

    fireEvent.click(screen.getAllByRole("button", { name: "Subir archivos" })[0]);
    const dialog = screen.getByRole("dialog", { name: "Elegir categoría para subir" });
    const continueButton = within(dialog).getByRole("button", { name: "Continuar a archivos" });
    expect(continueButton).toBeDisabled();
    fireEvent.change(within(dialog).getByRole("combobox", { name: "Categoría de destino" }), {
      target: { value: "categoria-cad" },
    });
    fireEvent.click(continueButton);
    const file = new File(["plano"], "plano-explicito.dwg", { type: "application/acad" });
    fireEvent.change(screen.getByLabelText("Elegir archivos para subir"), { target: { files: [file] } });

    await waitFor(() => expect(uploadProjectDocument).toHaveBeenCalledWith(expect.objectContaining({
      categoryId: "categoria-cad",
      folderId: null,
      file,
    })));
  });

  it("ofrece carpetas anidadas en el destino de movimiento", async () => {
    const rootFolder: ProjectFolder = {
      id: "carpeta-raiz", project_id: "obra-1", category_id: "categoria-cad", parent_id: null,
      name: "Planos", deleted_at: null, purge_after: null, row_version: 1,
      created_at: "2026-08-10T12:00:00Z", updated_at: "2026-08-10T12:00:00Z",
    };
    const nestedFolder: ProjectFolder = { ...rootFolder, id: "carpeta-nivel-2", parent_id: rootFolder.id, name: "Aprobados" };
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage, total: 1, items: [documentItem("documento-pdf", "memoria.pdf", "pdf")],
    });
    vi.mocked(getProjectDocumentFolders).mockImplementation(async (_projectId, _categoryId, parentId) => {
      if (parentId === null) return [rootFolder];
      if (parentId === rootFolder.id) return [nestedFolder];
      return [];
    });
    renderFilesPage();
    fireEvent.click(await screen.findByRole("checkbox", { name: "Seleccionar memoria.pdf" }));
    fireEvent.click(screen.getByRole("button", { name: /Mover selecci/ }));

    const folderSelect = screen.getByRole("combobox", { name: "Carpeta de destino" });
    expect(await within(folderSelect).findByRole("option", { name: /Planos.*Aprobados/ })).toBeInTheDocument();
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

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de modelo-general.rvt" }));
    const details = screen.getByRole("complementary", { name: "Detalles del elemento" });
    expect(details).toHaveTextContent("modelo-general.rvt");
    expect(screen.getByRole("button", { name: "Descargar modelo-general.rvt" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Vista previa de modelo-general.rvt" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Abrir detalles de memoria-estructural.pdf" }));
    expect(details).toHaveTextContent("memoria-estructural.pdf");
    expect(screen.getByRole("button", { name: "Vista previa de memoria-estructural.pdf" })).toBeInTheDocument();
  });

  it("distingue la carga del detalle de un error al leer su historial", async () => {
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage,
      total: 1,
      items: [documentItem("documento-pdf", "memoria.pdf", "pdf")],
    });
    vi.mocked(getProjectDocument).mockImplementation(() => new Promise(() => undefined));
    vi.mocked(getProjectDocumentRevisions).mockRejectedValue(new Error("No se pudo leer el historial remoto"));
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de memoria.pdf" }));
    const detail = screen.getByRole("complementary", { name: "Detalles del elemento" });

    expect(await within(detail).findByRole("status", { name: "" })).toHaveTextContent("Leyendo detalle del documento");
    expect(await within(detail).findByRole("alert")).toHaveTextContent("No se pudo leer el historial remoto");
    expect(within(detail).queryByRole("list")).not.toBeInTheDocument();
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

    fireEvent.doubleClick(await screen.findByRole("button", { name: "Abrir detalles de Planos aprobados" }));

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

  it("selecciona una página y un rango visible con Shift sin abrir los documentos", async () => {
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage,
      total: 3,
      items: [
        documentItem("documento-1", "plano-a.pdf", "pdf"),
        documentItem("documento-2", "plano-b.pdf", "pdf"),
        documentItem("documento-3", "plano-c.pdf", "pdf"),
      ],
    });
    renderFilesPage();

    const first = await screen.findByRole("checkbox", { name: "Seleccionar plano-a.pdf" });
    const third = screen.getByRole("checkbox", { name: "Seleccionar plano-c.pdf" });
    fireEvent.click(first);
    fireEvent.keyDown(third, { key: "Shift" });

    expect(screen.getByText("3 seleccionados")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Seleccionar página" })).toBeChecked();
    expect(screen.getByRole("complementary", { name: "Detalles del elemento" })).toHaveTextContent("Sin selección");
  });

  it("descarga la selección exacta con documentos y carpetas visibles", async () => {
    const folder: ProjectFolder = {
      id: "carpeta-planos",
      project_id: "obra-1",
      category_id: "categoria-cad",
      parent_id: null,
      name: "Planos aprobados",
      deleted_at: null,
      purge_after: null,
      row_version: 4,
      created_at: "2026-08-10T12:00:00Z",
      updated_at: "2026-08-10T12:00:00Z",
    };
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage,
      total: 2,
      items: [folderItem(folder), documentItem("documento-pdf", "memoria.pdf", "pdf")],
    });
    vi.mocked(downloadProjectDocumentSelection).mockResolvedValue({
      blob: new Blob(["zip"], { type: "application/zip" }),
      filename: "obra-1-seleccion.zip",
    });
    renderFilesPage();

    fireEvent.click(await screen.findByRole("checkbox", { name: "Seleccionar Planos aprobados" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Seleccionar memoria.pdf" }));
    fireEvent.click(screen.getByRole("button", { name: "Descargar selección" }));

    await waitFor(() => expect(downloadProjectDocumentSelection).toHaveBeenCalledWith("obra-1", {
      document_ids: ["documento-pdf"],
      folder_ids: ["carpeta-planos"],
      include_history: false,
    }));
    expect(triggerDocumentDownload).toHaveBeenCalledWith(expect.objectContaining({
      filename: "obra-1-seleccion.zip",
    }), "documentos-seleccionados.zip");
  });

  it("mueve con versiones y conserva la selección al explicar un conflicto 409", async () => {
    const reportsCategory: DocumentCategory = {
      ...categories[0],
      id: "categoria-informes",
      key: "reports",
      name: "Informes",
      sort_order: 20,
    };
    vi.mocked(getProjectDocumentCategories).mockResolvedValue([...categories, reportsCategory]);
    vi.mocked(getProjectDocumentItems).mockImplementation(async (_projectId, input) => ({
      ...emptyPage,
      total: input.categoryId === "categoria-cad" ? 1 : 0,
      items: input.categoryId === "categoria-cad"
        ? [documentItem("documento-pdf", "memoria.pdf", "pdf")]
        : [],
    }));
    vi.mocked(bulkMoveProjectDocuments).mockRejectedValue(new ApiError(
      "Versión obsoleta",
      409,
      "DOCUMENT_VERSION_CONFLICT",
    ));
    renderFilesPage();

    fireEvent.click(await screen.findByRole("checkbox", { name: "Seleccionar memoria.pdf" }));
    fireEvent.click(screen.getByRole("button", { name: "Mover selección" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Categoría de destino" }), {
      target: { value: "categoria-informes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar movimiento" }));

    await waitFor(() => expect(bulkMoveProjectDocuments).toHaveBeenCalledWith("obra-1", {
      document_ids: ["documento-pdf"],
      folder_ids: [],
      row_versions: { "documento-pdf": 1 },
      category_id: "categoria-informes",
      folder_id: null,
    }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Otra operación actualizó este archivo; revisa los datos nuevos.",
    );
    expect(screen.getByText("1 seleccionado")).toBeInTheDocument();
  });

  it("confirma descargar toda la obra e incluir su historial", async () => {
    vi.mocked(downloadAllProjectDocuments).mockResolvedValue({
      blob: new Blob(["zip"], { type: "application/zip" }),
      filename: "obra-1-completa.zip",
    });
    renderFilesPage();
    await screen.findByRole("heading", { name: "Aún no hay archivos aquí" });

    fireEvent.click(screen.getByRole("button", { name: "Descargar toda la obra" }));
    expect(screen.getByText(/Tamaño actual estimado/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Incluir historial de revisiones" }));
    fireEvent.click(screen.getByRole("button", { name: "Preparar descarga" }));

    await waitFor(() => expect(downloadAllProjectDocuments).toHaveBeenCalledWith("obra-1", true));
    expect(triggerDocumentDownload).toHaveBeenCalledWith(expect.objectContaining({
      filename: "obra-1-completa.zip",
    }), "documentos-obra.zip");
  });

  it("edita metadatos y etiquetas usando la version vigente", async () => {
    const selected = documentItem("documento-pdf", "memoria.pdf", "pdf").document!;
    const reportsCategory: DocumentCategory = {
      ...categories[0], id: "categoria-informes", key: "reports", name: "Informes", sort_order: 20,
    };
    vi.mocked(getProjectDocumentCategories).mockResolvedValue([...categories, reportsCategory]);
    vi.mocked(getProjectDocumentItems).mockImplementation(async (_projectId, input) => ({
      ...emptyPage,
      total: input.categoryId === categories[0].id ? 1 : 0,
      items: input.categoryId === categories[0].id ? [{ kind: "document", folder: null, document: selected }] : [],
    }));
    vi.mocked(getProjectDocument).mockResolvedValue(selected);
    vi.mocked(updateProjectDocument).mockResolvedValue({
      ...selected,
      title: "Memoria estructural",
      description: "Versi\u00f3n aprobada",
      category_id: reportsCategory.id,
      category: reportsCategory,
      row_version: 2,
      tags: [{ id: "tag-aprobado", name: "aprobado" }, { id: "tag-entrega", name: "entrega" }],
    });
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de memoria.pdf" }));
    fireEvent.change(await screen.findByRole("textbox", { name: "Nombre" }), { target: { value: "Memoria estructural" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Descripci\u00f3n" }), { target: { value: "Versi\u00f3n aprobada" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Categor\u00eda" }), { target: { value: reportsCategory.id } });
    fireEvent.change(screen.getByRole("textbox", { name: "Etiquetas" }), { target: { value: "aprobado, entrega" } });
    const saveButton = screen.getByRole("button", { name: "Guardar cambios" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    await waitFor(() => expect(updateProjectDocument).toHaveBeenCalledWith("obra-1", "documento-pdf", {
      name: "Memoria estructural",
      description: "Versi\u00f3n aprobada",
      category_id: "categoria-informes",
      tag_names: ["aprobado", "entrega"],
      row_version: 1,
    }));
  });

  it("explica un conflicto al editar y refresca el detalle sin cerrar el formulario", async () => {
    const selected = documentItem("documento-pdf", "memoria.pdf", "pdf").document!;
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage, total: 1, items: [{ kind: "document", folder: null, document: selected }],
    });
    vi.mocked(getProjectDocument).mockResolvedValue(selected);
    vi.mocked(updateProjectDocument).mockRejectedValue(new ApiError("Versi\u00f3n obsoleta", 409, "DOCUMENT_VERSION_CONFLICT"));
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de memoria.pdf" }));
    const name = await screen.findByRole("textbox", { name: "Nombre" });
    fireEvent.change(name, { target: { value: "Memoria coordinada" } });
    const saveButton = screen.getByRole("button", { name: "Guardar cambios" });
    await waitFor(() => expect(saveButton).toBeEnabled());
    fireEvent.click(saveButton);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Otra operaci\u00f3n actualiz\u00f3 este archivo; revisa los datos nuevos.",
    );
    expect(name).toHaveValue("Memoria coordinada");
    await waitFor(() => expect(getProjectDocument).toHaveBeenCalledTimes(2));
  });

  it("muestra historial, descarga una revision y permite subir una nueva", async () => {
    const selected = documentItem("documento-pdf", "memoria.pdf", "pdf").document!;
    const previous: DocumentRevision = {
      ...selected.current_revision,
      id: "revision-anterior",
      revision_number: 1,
      note: "Primera entrega",
      created_at: "2026-08-09T14:00:00Z",
    };
    const current: DocumentRevision = { ...selected.current_revision, id: "revision-vigente", revision_number: 2 };
    selected.current_revision = current;
    selected.revision_count = 2;
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage, total: 1, items: [{ kind: "document", folder: null, document: selected }],
    });
    vi.mocked(getProjectDocument).mockResolvedValue(selected);
    vi.mocked(getProjectDocumentRevisions).mockResolvedValue([current, previous]);
    vi.mocked(downloadProjectDocumentRevision).mockResolvedValue({
      blob: new Blob(["pdf"], { type: "application/pdf" }), filename: "memoria-r1.pdf",
    });
    vi.mocked(uploadProjectDocumentRevision).mockResolvedValue({ canceled: true });
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de memoria.pdf" }));
    expect(await screen.findByRole("heading", { name: "Historial de revisiones" })).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Descargar revisi\u00f3n R1" }));
    await waitFor(() => expect(downloadProjectDocumentRevision).toHaveBeenCalledWith(
      "obra-1", "documento-pdf", "revision-anterior",
    ));
    expect(triggerDocumentDownload).toHaveBeenCalledWith(expect.objectContaining({ filename: "memoria-r1.pdf" }), "memoria.pdf");

    const revisionFile = new File(["nueva"], "memoria-r3.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("Subir nueva revisi\u00f3n de memoria.pdf"), { target: { files: [revisionFile] } });
    await waitFor(() => expect(uploadProjectDocumentRevision).toHaveBeenCalledWith(expect.objectContaining({
      projectId: "obra-1", documentId: "documento-pdf", file: revisionFile,
    })));
  });

  it("abre una vista previa autenticada en un dialogo y libera su URL al cerrar", async () => {
    const selected = documentItem("documento-pdf", "memoria.pdf", "pdf").document!;
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage, total: 1, items: [{ kind: "document", folder: null, document: selected }],
    });
    vi.mocked(getProjectDocument).mockResolvedValue(selected);
    vi.mocked(previewProjectDocumentRevision).mockResolvedValue({
      blob: new Blob(["pdf"], { type: "application/pdf" }), filename: "memoria.pdf",
    });
    const createObjectUrl = vi.fn(() => "blob:preview-seguro");
    const revokeObjectUrl = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: createObjectUrl, revokeObjectURL: revokeObjectUrl });
    renderFilesPage();

    fireEvent.click(await screen.findByRole("button", { name: "Abrir detalles de memoria.pdf" }));
    fireEvent.click(await screen.findByRole("button", { name: "Vista previa de memoria.pdf" }));
    expect(await screen.findByRole("dialog", { name: "Vista previa de memoria.pdf" })).toBeInTheDocument();
    expect(screen.getByTitle("Vista previa de memoria.pdf")).toHaveAttribute("src", "blob:preview-seguro");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Vista previa de memoria.pdf" })).not.toBeInTheDocument();
    expect(revokeObjectUrl).toHaveBeenCalledWith("blob:preview-seguro");
  });

  it("envia a papelera y restaura o purga elementos con confirmacion", async () => {
    const selected = documentItem("documento-pdf", "memoria.pdf", "pdf").document!;
    const deleted = { ...selected, deleted_at: "2026-08-01T12:00:00Z", purge_after: "2026-08-05T12:00:00Z", row_version: 6 };
    const trashPage: DocumentTrashPage = {
      items: [{ kind: "document", folder: null, document: deleted }], total: 1, limit: 50, offset: 0,
    };
    vi.mocked(getProjectDocumentItems).mockResolvedValue({
      ...emptyPage, total: 1, items: [{ kind: "document", folder: null, document: selected }],
    });
    vi.mocked(getProjectDocumentTrash).mockResolvedValue(trashPage);
    vi.mocked(trashProjectDocuments).mockResolvedValue({ document_count: 1, folder_count: 0 });
    vi.mocked(restoreProjectDocuments).mockResolvedValue({ document_count: 1, folder_count: 0 });
    vi.mocked(purgeProjectDocumentTrashItem).mockResolvedValue(undefined);
    renderFilesPage();

    fireEvent.click(await screen.findByRole("checkbox", { name: "Seleccionar memoria.pdf" }));
    fireEvent.click(screen.getByRole("button", { name: "Enviar a papelera" }));
    await waitFor(() => expect(trashProjectDocuments).toHaveBeenCalledWith("obra-1", {
      document_ids: ["documento-pdf"], folder_ids: [], row_versions: { "documento-pdf": 1 },
    }));

    fireEvent.click(screen.getByRole("button", { name: "Papelera" }));
    fireEvent.click(await screen.findByRole("button", { name: "Restaurar memoria.pdf" }));
    await waitFor(() => expect(restoreProjectDocuments).toHaveBeenCalledWith("obra-1", {
      document_ids: ["documento-pdf"], folder_ids: [], row_versions: { "documento-pdf": 6 },
    }));
    fireEvent.click(screen.getByRole("button", { name: "Eliminar definitivamente memoria.pdf" }));
    expect(screen.getByRole("dialog", { name: "Eliminar memoria.pdf definitivamente" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirmar eliminaci\u00f3n definitiva" }));
    await waitFor(() => expect(purgeProjectDocumentTrashItem).toHaveBeenCalledWith(
      "obra-1", "document", "documento-pdf",
    ));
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
    const save = screen.getByRole("button", { name: "Guardar carpeta" });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByRole("combobox", { name: "Categoría de la carpeta" }), {
      target: { value: "categoria-cad" },
    });
    fireEvent.click(save);

    await waitFor(() => expect(createProjectDocumentFolder).toHaveBeenCalledWith("obra-1", {
      category_id: "categoria-cad",
      parent_id: null,
      name: "Entregables",
    }));
  });
});
