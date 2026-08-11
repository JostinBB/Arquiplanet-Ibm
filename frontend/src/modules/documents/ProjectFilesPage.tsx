import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useDeferredValue, useRef, useState } from "react";
import { useParams } from "react-router-dom";

import { api } from "../../shared/api";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import type { DocumentItem, DocumentItemPage, Project, ProjectFolder } from "../../shared/types";
import { DocumentDetailPanel } from "./DocumentDetailPanel";
import { DocumentSidebar } from "./DocumentSidebar";
import { DocumentWorkspace, type DocumentView } from "./DocumentWorkspace";
import { UploadQueue, type UploadQueueItem } from "./UploadQueue";
import { triggerDocumentDownload } from "./documentDownload";
import {
  downloadProjectDocument,
  createProjectDocumentFolder,
  getProjectDocumentCategories,
  getProjectDocumentFolders,
  getProjectDocumentItems,
  previewProjectDocumentRevision,
  uploadProjectDocument,
} from "./documentApi";

const EMPTY_STORAGE = { used_bytes: 0, document_count: 0, deleted_count: 0 };

function uploadErrorMessage(error: unknown): string {
  if (!(error instanceof Error)) return "No se pudo cargar el archivo.";
  const code = "code" in error && typeof error.code === "string" ? error.code : "";
  if (code === "DOCUMENT_FILE_TOO_LARGE") return "El archivo supera el límite de 2 GB.";
  if (code === "DOCUMENT_FILE_TYPE_BLOCKED") return "Este tipo de archivo puede ejecutar programas y no se admite.";
  if (code === "DOCUMENT_NAME_EXISTS") return "Ya existe otro elemento con ese nombre en esta carpeta.";
  if (code === "PROJECT_ARCHIVED_READ_ONLY") return "La obra está archivada y es de solo lectura.";
  return error.message;
}

function initialDocumentView(): DocumentView {
  return window.localStorage.getItem("arquiplanet.documents.view") === "grid" ? "grid" : "list";
}

function folderDocumentItem(folder: ProjectFolder): DocumentItem {
  return { kind: "folder", folder, document: null };
}

export function ProjectFilesPage({ projectId }: { projectId: string }) {
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | null>(null);
  const [selectedItem, setSelectedItem] = useState<DocumentItem | null>(null);
  const [folderTrail, setFolderTrail] = useState<ProjectFolder[]>([]);
  const [uploadItems, setUploadItems] = useState<UploadQueueItem[]>([]);
  const [view, setView] = useState<DocumentView>(initialDocumentView);
  const [search, setSearch] = useState("");
  const [folderDialogOpen, setFolderDialogOpen] = useState(false);
  const [folderName, setFolderName] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const fileInputRef = useRef<HTMLInputElement>(null);
  const queryClient = useQueryClient();

  const project = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.get<Project>(`/projects/${projectId}?include_archived=true`),
  });
  const categories = useQuery({
    queryKey: ["document-categories", projectId],
    queryFn: () => getProjectDocumentCategories(projectId),
  });
  const visibleCategoryIds = selectedCategoryId
    ? [selectedCategoryId]
    : (categories.data ?? []).map((category) => category.id);
  const uploadCategoryId = selectedCategoryId ?? categories.data?.[0]?.id ?? "";
  const currentFolder = folderTrail.at(-1) ?? null;
  const folders = useQuery({
    queryKey: ["document-folders", projectId, visibleCategoryIds, null],
    queryFn: async () => {
      const groups = await Promise.all(visibleCategoryIds.map((categoryId) => (
        getProjectDocumentFolders(projectId, categoryId, null, false)
      )));
      const unique = new Map<string, ProjectFolder>();
      for (const folder of groups.flat()) unique.set(folder.id, folder);
      return Array.from(unique.values());
    },
    enabled: visibleCategoryIds.length > 0,
  });
  const items = useQuery({
    queryKey: ["document-items", projectId, visibleCategoryIds, currentFolder?.id ?? null, deferredSearch],
    queryFn: async (): Promise<DocumentItemPage> => {
      const pages = await Promise.all(visibleCategoryIds.map((categoryId) => (
        getProjectDocumentItems(projectId, {
          categoryId,
          folderId: currentFolder?.id ?? null,
          query: deferredSearch,
          type: "all",
          sort: "name_asc",
          includeDeleted: false,
          limit: 50,
          offset: 0,
        })
      )));
      return {
        items: pages.flatMap((page) => page.items),
        total: pages.reduce((total, page) => total + page.total, 0),
        limit: pages.reduce((total, page) => total + page.limit, 0),
        offset: 0,
        storage: pages[0]?.storage ?? EMPTY_STORAGE,
      };
    },
    enabled: visibleCategoryIds.length > 0,
  });
  const createFolder = useMutation({
    mutationFn: (name: string) => createProjectDocumentFolder(projectId, {
      category_id: uploadCategoryId,
      parent_id: currentFolder?.id ?? null,
      name,
    }),
    onSuccess: async () => {
      setFolderDialogOpen(false);
      setFolderName("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
      ]);
    },
  });

  const runUpload = useCallback((id: string, file: File, controller: AbortController) => {
    void uploadProjectDocument({
      projectId,
      categoryId: uploadCategoryId,
      folderId: currentFolder?.id ?? null,
      file,
      signal: controller.signal,
      onProgress: (progress) => setUploadItems((current) => current.map((item) => (
        item.id === id ? { ...item, progress } : item
      ))),
    }).then(async (outcome) => {
      if ("canceled" in outcome) {
        setUploadItems((current) => current.map((item) => (
          item.id === id ? { ...item, status: "canceled" } : item
        )));
        return;
      }
      setUploadItems((current) => current.map((item) => (
        item.id === id
          ? { ...item, status: "success", progress: { loaded: file.size, total: file.size, percent: 100 } }
          : item
      )));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-detail", projectId] }),
      ]);
    }).catch((error: unknown) => {
      setUploadItems((current) => current.map((item) => (
        item.id === id ? { ...item, status: "error", error: uploadErrorMessage(error) } : item
      )));
    });
  }, [currentFolder?.id, projectId, queryClient, uploadCategoryId]);

  const queueFiles = useCallback((files: File[]) => {
    if (!uploadCategoryId) return;
    const additions = files.map((file, index): UploadQueueItem => ({
      id: `${Date.now()}-${index}-${file.name}`,
      file,
      status: "uploading",
      progress: { loaded: 0, total: file.size, percent: 0 },
      error: null,
      controller: new AbortController(),
    }));
    setUploadItems((current) => [...current, ...additions]);
    for (const item of additions) runUpload(item.id, item.file, item.controller);
  }, [runUpload, uploadCategoryId]);

  const cancelUpload = (id: string) => {
    uploadItems.find((item) => item.id === id)?.controller.abort();
  };
  const retryUpload = (id: string) => {
    const previous = uploadItems.find((item) => item.id === id);
    if (!previous) return;
    const controller = new AbortController();
    setUploadItems((current) => current.map((item) => (
      item.id === id
        ? { ...item, status: "uploading", error: null, progress: { loaded: 0, total: item.file.size, percent: 0 }, controller }
        : item
    )));
    runUpload(id, previous.file, controller);
  };
  const changeView = (nextView: DocumentView) => {
    window.localStorage.setItem("arquiplanet.documents.view", nextView);
    setView(nextView);
  };
  const selectCategory = (categoryId: string | null) => {
    setSelectedCategoryId(categoryId);
    setFolderTrail([]);
    setSelectedItem(null);
  };
  const openFolder = (item: DocumentItem) => {
    const folder = item.folder;
    if (!folder) return;
    setSelectedCategoryId(folder.category_id);
    setSelectedItem(item);
    setFolderTrail((current) => {
      const existingIndex = current.findIndex((entry) => entry.id === folder.id);
      return existingIndex >= 0 ? current.slice(0, existingIndex + 1) : [...current, folder];
    });
  };
  const openSidebarFolder = (folder: ProjectFolder) => {
    setSelectedCategoryId(folder.category_id);
    setSelectedItem(folderDocumentItem(folder));
    setFolderTrail([folder]);
  };
  const navigateBreadcrumb = (index: number) => {
    setFolderTrail((current) => index < 0 ? [] : current.slice(0, index + 1));
    setSelectedItem(null);
  };
  const downloadItem = (item: DocumentItem) => {
    if (!item.document) return;
    void downloadProjectDocument(projectId, item.document.id).then((download) => {
      triggerDocumentDownload(download, item.document?.title ?? "archivo");
    });
  };
  const previewItem = (item: DocumentItem) => {
    const document = item.document;
    if (!document?.current_revision.preview_kind) return;
    void previewProjectDocumentRevision(projectId, document.id, document.current_revision.id).then((preview) => {
      const url = URL.createObjectURL(preview.blob);
      window.open(url, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
    });
  };

  if (project.isLoading || categories.isLoading) {
    return <section className="page-stack"><LoadingBlock /></section>;
  }
  const error = project.error ?? categories.error ?? folders.error ?? items.error;
  if (error || !project.data) {
    return <section className="page-stack"><Feedback error={error ?? new Error("No se pudo cargar la obra.")} /></section>;
  }
  const isArchived = project.data.status === "archived" || project.data.archived_at !== null;
  const openFilePicker = () => fileInputRef.current?.click();
  const openFolderDialog = () => {
    setFolderName("");
    createFolder.reset();
    setFolderDialogOpen(true);
  };

  return (
    <section className="page-stack documents-page">
      <PageHeader
        index={String(project.data.display_number).padStart(2, "0")}
        title="Archivos de la obra"
        description={project.data.name}
        actions={(
          <>
            <label className="documents-search">
              <span className="sr-only">Buscar archivos</span>
              <input
                type="search"
                aria-label="Buscar archivos"
                placeholder="Buscar en la obra…"
                value={search}
                onChange={(event) => setSearch(event.currentTarget.value)}
              />
            </label>
            {isArchived ? null : (
              <>
                <button className="button primary" type="button" onClick={openFilePicker}>Subir archivos</button>
                <button className="button ghost" type="button" onClick={openFolderDialog}>Crear carpeta</button>
              </>
            )}
          </>
        )}
      />
      {isArchived ? (
        <p className="documents-readonly-banner" role="status">Obra archivada · Solo lectura</p>
      ) : (
        <input
          ref={fileInputRef}
          className="documents-file-input"
          type="file"
          multiple
          aria-label="Elegir archivos para subir"
          onChange={(event) => {
            queueFiles(Array.from(event.currentTarget.files ?? []));
            event.currentTarget.value = "";
          }}
        />
      )}
      <div className="documents-shell">
        <DocumentSidebar
          categories={categories.data ?? []}
          folders={folders.data ?? []}
          selectedCategoryId={selectedCategoryId}
          storage={items.data?.storage ?? EMPTY_STORAGE}
          onSelectCategory={selectCategory}
          onOpenFolder={openSidebarFolder}
        />
        <DocumentWorkspace
          items={items.data?.items ?? []}
          isLoading={folders.isLoading || items.isLoading}
          canUpload={!isArchived}
          view={view}
          selectedItemId={selectedItem?.folder?.id ?? selectedItem?.document?.id ?? null}
          folderTrail={folderTrail}
          onUpload={openFilePicker}
          onCreateFolder={openFolderDialog}
          onFiles={queueFiles}
          onOpenFolder={openFolder}
          onNavigateBreadcrumb={navigateBreadcrumb}
          onSelectItem={setSelectedItem}
          onViewChange={changeView}
        />
        <DocumentDetailPanel
          item={selectedItem}
          onDownload={downloadItem}
          onPreview={previewItem}
          onOpenFolder={openFolder}
        />
      </div>
      <UploadQueue items={uploadItems} onCancel={cancelUpload} onRetry={retryUpload} />
      {folderDialogOpen && !isArchived ? (
        <div className="documents-dialog-backdrop" role="presentation">
          <section
            className="documents-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-folder-title"
          >
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const name = folderName.trim();
                if (name && uploadCategoryId) createFolder.mutate(name);
              }}
            >
              <header>
                <p className="eyebrow">Organizar archivos</p>
                <h2 id="create-folder-title">Nueva carpeta</h2>
              </header>
              <label className="field">
                <span>Nombre de la carpeta</span>
                <input
                  autoFocus
                  value={folderName}
                  maxLength={160}
                  onChange={(event) => setFolderName(event.currentTarget.value)}
                />
              </label>
              {createFolder.error ? <Feedback error={createFolder.error} /> : null}
              <footer>
                <button
                  className="button ghost"
                  type="button"
                  onClick={() => setFolderDialogOpen(false)}
                  disabled={createFolder.isPending}
                >
                  Cancelar
                </button>
                <button
                  className="button primary"
                  type="submit"
                  disabled={!folderName.trim() || !uploadCategoryId || createFolder.isPending}
                >
                  {createFolder.isPending ? "Creando…" : "Guardar carpeta"}
                </button>
              </footer>
            </form>
          </section>
        </div>
      ) : null}
    </section>
  );
}

export function ProjectFilesRoute() {
  const { projectId } = useParams();
  if (!projectId) return <Feedback error={new Error("No se indicó el proyecto.")} />;
  return <ProjectFilesPage projectId={projectId} />;
}
