import { useInfiniteQuery, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";

import { ApiError, api } from "../../shared/api";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import type { DocumentItem, DocumentItemPage, DocumentRevision, DocumentTrashItem, Project, ProjectFolder } from "../../shared/types";
import { AccessibleDialog } from "./AccessibleDialog";
import { DocumentDetailPanel, type DocumentEditInput } from "./DocumentDetailPanel";
import { DocumentPreviewModal, type DocumentPreviewTarget } from "./DocumentPreviewModal";
import { DocumentSidebar } from "./DocumentSidebar";
import { DocumentTrashView } from "./DocumentTrashView";
import { DocumentWorkspace, type DocumentView } from "./DocumentWorkspace";
import { UploadQueue, type UploadQueueItem } from "./UploadQueue";
import { triggerDocumentDownload } from "./documentDownload";
import {
  bulkMoveProjectDocuments,
  createProjectDocumentFolder,
  downloadAllProjectDocuments,
  downloadProjectDocument,
  downloadProjectDocumentRevision,
  downloadProjectDocumentSelection,
  getProjectDocument,
  getProjectDocumentCategories,
  getProjectDocumentFolders,
  getProjectDocumentItems,
  getProjectDocumentRevisions,
  getProjectDocumentTrash,
  purgeProjectDocumentTrashItem,
  restoreProjectDocuments,
  trashProjectDocuments,
  updateProjectDocument,
  uploadProjectDocument,
  uploadProjectDocumentRevision,
} from "./documentApi";

const EMPTY_STORAGE = { used_bytes: 0, document_count: 0, deleted_count: 0 };
const DOCUMENT_PAGE_SIZE = 50;

interface MoveFolderOption {
  folder: ProjectFolder;
  depth: number;
  path: string;
  ancestorIds: string[];
}

async function loadMoveFolderTree(projectId: string, categoryId: string): Promise<MoveFolderOption[]> {
  const options: MoveFolderOption[] = [];
  let parents: Array<{ id: string | null; depth: number; path: string; ancestorIds: string[] }> = [
    { id: null, depth: 0, path: "", ancestorIds: [] },
  ];
  const visited = new Set<string>();
  while (parents.length) {
    const groups = await Promise.all(parents.map(async (parent) => ({
      parent,
      folders: await getProjectDocumentFolders(projectId, categoryId, parent.id, false),
    })));
    const nextParents: typeof parents = [];
    for (const { parent, folders } of groups) {
      for (const folder of folders) {
        if (visited.has(folder.id)) continue;
        visited.add(folder.id);
        const path = parent.path ? `${parent.path} / ${folder.name}` : folder.name;
        const ancestorIds = [...parent.ancestorIds, folder.id];
        options.push({ folder, depth: parent.depth, path, ancestorIds });
        nextParents.push({ id: folder.id, depth: parent.depth + 1, path, ancestorIds });
      }
    }
    parents = nextParents;
  }
  return options;
}

function uploadErrorMessage(error: unknown): string {
  if (!(error instanceof Error)) return "No se pudo cargar el archivo.";
  const code = "code" in error && typeof error.code === "string" ? error.code : "";
  if (code === "DOCUMENT_FILE_TOO_LARGE") return "El archivo supera el límite de 2 GB.";
  if (code === "DOCUMENT_FILE_TYPE_BLOCKED") return "Este tipo de archivo puede ejecutar programas y no se admite.";
  if (code === "DOCUMENT_NAME_CONFLICT") return "Ya existe otro elemento con ese nombre en esta carpeta.";
  if (code === "PROJECT_ARCHIVED_READ_ONLY") return "La obra está archivada y es de solo lectura.";
  return error.message;
}

function purgeErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === "DOCUMENT_PURGE_NOT_READY") {
    return "El periodo de retención aún no termina; la eliminación definitiva sigue bloqueada.";
  }
  return error instanceof Error ? error.message : "No se pudo eliminar definitivamente el elemento.";
}

function initialDocumentView(): DocumentView {
  return window.localStorage.getItem("arquiplanet.documents.view") === "grid" ? "grid" : "list";
}

function folderDocumentItem(folder: ProjectFolder): DocumentItem {
  return { kind: "folder", folder, document: null };
}

function itemId(item: DocumentItem): string {
  return item.folder?.id ?? item.document?.id ?? "";
}

function selectionPayload(selectedItems: DocumentItem[]) {
  const documentIds: string[] = [];
  const folderIds: string[] = [];
  const rowVersions: Record<string, number> = {};
  for (const item of selectedItems) {
    const id = itemId(item);
    if (!id) continue;
    if (item.document) documentIds.push(id);
    if (item.folder) folderIds.push(id);
    rowVersions[id] = item.document?.row_version ?? item.folder?.row_version ?? 1;
  }
  return { document_ids: documentIds, folder_ids: folderIds, row_versions: rowVersions };
}

function storageSizeLabel(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024)).toLocaleString("es-EC")} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("es-EC", { maximumFractionDigits: 1 })} MB`;
}

export function ProjectFilesPage({ projectId }: { projectId: string }) {
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | null>(null);
  const [selectedItem, setSelectedItem] = useState<DocumentItem | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());
  const [folderTrail, setFolderTrail] = useState<ProjectFolder[]>([]);
  const [uploadItems, setUploadItems] = useState<UploadQueueItem[]>([]);
  const [view, setView] = useState<DocumentView>(initialDocumentView);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [itemPageCount, setItemPageCount] = useState(1);
  const [folderDialogOpen, setFolderDialogOpen] = useState(false);
  const [folderName, setFolderName] = useState("");
  const [folderCategoryId, setFolderCategoryId] = useState("");
  const [uploadDestinationDialogOpen, setUploadDestinationDialogOpen] = useState(false);
  const [uploadDestinationCategoryId, setUploadDestinationCategoryId] = useState("");
  const [moveDialogOpen, setMoveDialogOpen] = useState(false);
  const [moveCategoryId, setMoveCategoryId] = useState("");
  const [moveFolderId, setMoveFolderId] = useState("");
  const [downloadAllDialogOpen, setDownloadAllDialogOpen] = useState(false);
  const [includeHistory, setIncludeHistory] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [previewTarget, setPreviewTarget] = useState<DocumentPreviewTarget | null>(null);
  const [showTrash, setShowTrash] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const filePickerCategoryRef = useRef<string | null>(null);
  const pendingUploadFilesRef = useRef<File[] | null>(null);
  const selectionAnchorRef = useRef<number | null>(null);
  const queryClient = useQueryClient();

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
      setItemPageCount(1);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [search]);

  const project = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.get<Project>(`/projects/${projectId}?include_archived=true`),
  });
  const categories = useQuery({
    queryKey: ["document-categories", projectId],
    queryFn: () => getProjectDocumentCategories(projectId),
  });
  const visibleCategoryIds = useMemo(() => selectedCategoryId
    ? [selectedCategoryId]
    : (categories.data ?? []).map((category) => category.id), [categories.data, selectedCategoryId]);
  const currentFolder = folderTrail.at(-1) ?? null;
  const activeCategoryId = selectedCategoryId ?? currentFolder?.category_id ?? "";
  const folders = useQuery({
    queryKey: ["document-folders", projectId, selectedCategoryId, null],
    queryFn: () => getProjectDocumentFolders(projectId, selectedCategoryId!, null, false),
    enabled: Boolean(selectedCategoryId),
  });
  const itemDescriptors = useMemo(() => visibleCategoryIds.flatMap((categoryId) => (
    Array.from({ length: itemPageCount }, (_, pageIndex) => ({ categoryId, pageIndex }))
  )), [itemPageCount, visibleCategoryIds]);
  const itemQueries = useQueries({
    queries: itemDescriptors.map(({ categoryId, pageIndex }) => ({
      queryKey: ["document-items", projectId, categoryId, currentFolder?.id ?? null, debouncedSearch, pageIndex],
      queryFn: () => getProjectDocumentItems(projectId, {
        categoryId,
        folderId: currentFolder?.id ?? null,
        query: debouncedSearch,
        type: "all" as const,
        sort: "name_asc" as const,
        includeDeleted: false,
        limit: DOCUMENT_PAGE_SIZE,
        offset: pageIndex * DOCUMENT_PAGE_SIZE,
      }),
      enabled: visibleCategoryIds.length > 0,
    })),
  });
  const itemsData = useMemo<DocumentItemPage>(() => {
    const unique = new Map<string, DocumentItem>();
    const totals = new Map<string, number>();
    let storage = EMPTY_STORAGE;
    itemQueries.forEach((query, index) => {
      const page = query.data;
      if (!page) return;
      const descriptor = itemDescriptors[index];
      if (descriptor.pageIndex === 0) {
        totals.set(descriptor.categoryId, page.total);
        if (storage === EMPTY_STORAGE) storage = page.storage;
      }
      for (const item of page.items) unique.set(itemId(item), item);
    });
    return {
      items: Array.from(unique.values()),
      total: Array.from(totals.values()).reduce((sum, total) => sum + total, 0),
      limit: DOCUMENT_PAGE_SIZE * Math.max(visibleCategoryIds.length, 1),
      offset: 0,
      storage,
    };
  }, [itemDescriptors, itemQueries, visibleCategoryIds.length]);
  const itemError = itemQueries.find((query) => query.error)?.error ?? null;
  const itemsLoading = itemQueries.some((query, index) => (
    itemDescriptors[index]?.pageIndex === 0 && query.isLoading
  ));
  const itemsLoadingMore = itemPageCount > 1 && itemQueries.some((query, index) => (
    itemDescriptors[index]?.pageIndex === itemPageCount - 1 && query.isFetching
  ));
  const itemTotalsByCategory = new Map<string, number>();
  const itemLoadedByCategory = new Map<string, number>();
  itemQueries.forEach((query, index) => {
    const descriptor = itemDescriptors[index];
    if (!descriptor || !query.data) return;
    if (descriptor.pageIndex === 0) itemTotalsByCategory.set(descriptor.categoryId, query.data.total);
    itemLoadedByCategory.set(
      descriptor.categoryId,
      (itemLoadedByCategory.get(descriptor.categoryId) ?? 0) + query.data.items.length,
    );
  });
  const hasMoreItems = visibleCategoryIds.some((categoryId) => (
    (itemLoadedByCategory.get(categoryId) ?? 0) < (itemTotalsByCategory.get(categoryId) ?? 0)
  ));
  const visibleItems = itemsData.items;
  const sidebarFolders = selectedCategoryId
    ? (folders.data ?? [])
    : visibleItems.flatMap((item) => item.folder && item.folder.parent_id === null ? [item.folder] : []);
  const selectedVisibleItems = visibleItems.filter((item) => selectedIds.has(itemId(item)));
  const selectedPayload = selectionPayload(selectedVisibleItems);
  const selectedDocumentId = selectedItem?.document?.id ?? null;
  const documentDetail = useQuery({
    queryKey: ["document-detail", projectId, selectedDocumentId],
    queryFn: () => getProjectDocument(projectId, selectedDocumentId!),
    enabled: Boolean(selectedDocumentId),
  });
  const revisions = useQuery({
    queryKey: ["document-revisions", projectId, selectedDocumentId],
    queryFn: () => getProjectDocumentRevisions(projectId, selectedDocumentId!),
    enabled: Boolean(selectedDocumentId),
  });
  const trash = useInfiniteQuery({
    queryKey: ["document-trash", projectId],
    queryFn: ({ pageParam }) => getProjectDocumentTrash(projectId, { limit: DOCUMENT_PAGE_SIZE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (lastPage) => {
      const nextOffset = lastPage.offset + lastPage.limit;
      return nextOffset < lastPage.total ? nextOffset : undefined;
    },
    enabled: showTrash,
  });
  const trashPage = useMemo(() => {
    const pages = trash.data?.pages ?? [];
    if (!pages.length) return undefined;
    return {
      items: pages.flatMap((page) => page.items),
      total: pages[0].total,
      limit: DOCUMENT_PAGE_SIZE,
      offset: 0,
    };
  }, [trash.data]);
  const moveFolders = useQuery({
    queryKey: ["document-move-folders", projectId, moveCategoryId],
    queryFn: () => loadMoveFolderTree(projectId, moveCategoryId),
    enabled: moveDialogOpen && Boolean(moveCategoryId),
  });
  const createFolder = useMutation({
    mutationFn: ({ name, categoryId }: { name: string; categoryId: string }) => createProjectDocumentFolder(projectId, {
      category_id: categoryId,
      parent_id: currentFolder?.id ?? null,
      name,
    }),
    onSuccess: async () => {
      setFolderDialogOpen(false);
      setFolderName("");
      setFolderCategoryId("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
      ]);
    },
  });
  const downloadSelection = useMutation({
    mutationFn: () => downloadProjectDocumentSelection(projectId, {
      document_ids: selectedPayload.document_ids,
      folder_ids: selectedPayload.folder_ids,
      include_history: false,
    }),
    onSuccess: (download) => triggerDocumentDownload(download, "documentos-seleccionados.zip"),
    onError: (error) => setActionError(error instanceof Error ? error.message : "No se pudo preparar la descarga."),
  });
  const downloadAll = useMutation({
    mutationFn: () => downloadAllProjectDocuments(projectId, includeHistory),
    onSuccess: (download) => {
      triggerDocumentDownload(download, "documentos-obra.zip");
      setDownloadAllDialogOpen(false);
    },
    onError: (error) => setActionError(error instanceof Error ? error.message : "No se pudo preparar la descarga."),
  });
  const moveSelection = useMutation({
    mutationFn: () => bulkMoveProjectDocuments(projectId, {
      ...selectedPayload,
      category_id: moveCategoryId,
      folder_id: moveFolderId || null,
    }),
    onSuccess: async () => {
      setMoveDialogOpen(false);
      setSelectedIds(new Set());
      setSelectedItem(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
      ]);
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.code === "DOCUMENT_VERSION_CONFLICT") {
        setActionError("Otra operación actualizó este archivo; revisa los datos nuevos.");
      } else if (error instanceof ApiError && error.code === "DOCUMENT_NAME_CONFLICT") {
        setActionError("Ya existe un elemento con ese nombre en el destino; elige otra carpeta.");
      } else {
        setActionError(error instanceof Error ? error.message : "No se pudo mover la selección.");
      }
      await queryClient.invalidateQueries({ queryKey: ["document-items", projectId] });
    },
  });
  const saveDocument = useMutation({
    mutationFn: ({ documentId, input }: { documentId: string; input: DocumentEditInput }) => (
      updateProjectDocument(projectId, documentId, input)
    ),
    onSuccess: async (updated) => {
      setDetailError(null);
      setSelectedItem({ kind: "document", folder: null, document: updated });
      queryClient.setQueryData(["document-detail", projectId, updated.id], updated);
      await queryClient.invalidateQueries({ queryKey: ["document-items", projectId] });
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.code === "DOCUMENT_VERSION_CONFLICT") {
        setDetailError("Otra operaci\u00f3n actualiz\u00f3 este archivo; revisa los datos nuevos.");
        await documentDetail.refetch();
      } else if (error instanceof ApiError && error.code === "DOCUMENT_NAME_CONFLICT") {
        setDetailError("Ya existe un documento con ese nombre en la ubicaci\u00f3n seleccionada.");
      } else {
        setDetailError(error instanceof Error ? error.message : "No se pudo guardar el documento.");
      }
    },
  });
  const uploadRevision = useMutation({
    mutationFn: ({ documentId, file }: { documentId: string; file: File }) => uploadProjectDocumentRevision({
      projectId,
      documentId,
      file,
    }),
    onSuccess: async (outcome) => {
      if ("canceled" in outcome) return;
      setDetailError(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-detail", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-revisions", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
      ]);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "DOCUMENT_REVISION_DUPLICATE") {
        setDetailError("Esta revisi\u00f3n es id\u00e9ntica a la vigente; selecciona un archivo diferente.");
      } else {
        setDetailError(error instanceof Error ? error.message : "No se pudo subir la revisi\u00f3n.");
      }
    },
  });
  const trashSelection = useMutation({
    mutationFn: () => trashProjectDocuments(projectId, selectedPayload),
    onSuccess: async () => {
      setSelectedIds(new Set());
      setSelectedItem(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-trash", projectId] }),
      ]);
    },
    onError: async (error) => {
      setActionError(error instanceof ApiError && error.code === "DOCUMENT_VERSION_CONFLICT"
        ? "Otra operaci\u00f3n actualiz\u00f3 la selecci\u00f3n; revisa los datos nuevos."
        : error instanceof Error ? error.message : "No se pudo enviar la selecci\u00f3n a papelera.");
      await queryClient.invalidateQueries({ queryKey: ["document-items", projectId] });
    },
  });
  const restoreTrashItem = useMutation({
    mutationFn: (item: DocumentTrashItem) => restoreProjectDocuments(projectId, selectionPayload([item])),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["document-trash", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-items", projectId] }),
        queryClient.invalidateQueries({ queryKey: ["document-folders", projectId] }),
      ]);
    },
    onError: async (error) => {
      const message = error instanceof ApiError && error.code === "DOCUMENT_RESTORE_NAME_CONFLICT"
        ? "Ya existe un elemento con ese nombre. Renombra el elemento activo antes de restaurar."
        : error instanceof ApiError && error.code === "DOCUMENT_VERSION_CONFLICT"
          ? "El elemento cambi\u00f3 mientras lo restaurabas; revisa la papelera actualizada."
          : error instanceof Error ? error.message : "No se pudo restaurar el elemento.";
      setActionError(message);
      await trash.refetch();
    },
  });
  const purgeTrashItem = useMutation({
    mutationFn: (item: DocumentTrashItem) => {
      const id = itemId(item);
      return purgeProjectDocumentTrashItem(projectId, item.kind, id);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["document-trash", projectId] });
    },
    onError: async (error) => {
      setActionError(error instanceof ApiError && error.code === "DOCUMENT_PURGE_NOT_READY"
        ? "El periodo de retenci\u00f3n a\u00fan no termina; la eliminaci\u00f3n definitiva sigue bloqueada."
        : error instanceof Error ? error.message : "No se pudo eliminar definitivamente el elemento.");
      await trash.refetch();
    },
  });

  const runUpload = useCallback((
    id: string,
    file: File,
    categoryId: string,
    folderId: string | null,
    controller: AbortController,
  ) => {
    void uploadProjectDocument({
      projectId,
      categoryId,
      folderId,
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
  }, [projectId, queryClient]);

  const queueFiles = useCallback((files: File[], categoryId: string) => {
    if (!categoryId) return;
    const additions = files.map((file, index): UploadQueueItem => ({
      id: `${Date.now()}-${index}-${file.name}`,
      file,
      categoryId,
      folderId: currentFolder?.id ?? null,
      status: "uploading",
      progress: { loaded: 0, total: file.size, percent: 0 },
      error: null,
      controller: new AbortController(),
    }));
    setUploadItems((current) => [...current, ...additions]);
    for (const item of additions) runUpload(item.id, item.file, item.categoryId, item.folderId, item.controller);
  }, [currentFolder?.id, runUpload]);

  const requestQueuedFiles = useCallback((files: File[]) => {
    if (activeCategoryId) {
      queueFiles(files, activeCategoryId);
      return;
    }
    pendingUploadFilesRef.current = files;
    setUploadDestinationCategoryId("");
    setUploadDestinationDialogOpen(true);
  }, [activeCategoryId, queueFiles]);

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
    runUpload(id, previous.file, previous.categoryId, previous.folderId, controller);
  };
  const changeView = (nextView: DocumentView) => {
    window.localStorage.setItem("arquiplanet.documents.view", nextView);
    setView(nextView);
  };
  const toggleSelection = (item: DocumentItem, index: number, extendRange: boolean) => {
    const id = itemId(item);
    if (!id) return;
    const anchorIndex = selectionAnchorRef.current;
    setSelectedIds((current) => {
      const next = new Set(current);
      if (extendRange && anchorIndex !== null) {
        const start = Math.min(anchorIndex, index);
        const end = Math.max(anchorIndex, index);
        for (const rangeItem of visibleItems.slice(start, end + 1)) {
          const rangeId = itemId(rangeItem);
          if (rangeId) next.add(rangeId);
        }
      } else if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
    selectionAnchorRef.current = index;
  };
  const togglePageSelection = () => {
    setSelectedIds((current) => {
      const next = new Set(current);
      const pageIds = visibleItems.map(itemId).filter(Boolean);
      const pageIsSelected = pageIds.every((id) => next.has(id));
      for (const id of pageIds) {
        if (pageIsSelected) next.delete(id);
        else next.add(id);
      }
      return next;
    });
  };
  const openMoveDialog = () => {
    const defaultCategoryId = selectedVisibleItems[0]?.folder?.category_id
      ?? selectedVisibleItems[0]?.document?.category_id
      ?? selectedCategoryId
      ?? "";
    setActionError(null);
    setMoveCategoryId(defaultCategoryId);
    setMoveFolderId("");
    setMoveDialogOpen(true);
  };
  const selectCategory = (categoryId: string | null) => {
    setItemPageCount(1);
    setSelectedCategoryId(categoryId);
    setFolderTrail([]);
    setSelectedItem(null);
    setSelectedIds(new Set());
    selectionAnchorRef.current = null;
  };
  const openFolder = (item: DocumentItem) => {
    const folder = item.folder;
    if (!folder) return;
    setItemPageCount(1);
    setSelectedCategoryId(folder.category_id);
    setSelectedItem(item);
    setSelectedIds(new Set());
    setFolderTrail((current) => {
      const existingIndex = current.findIndex((entry) => entry.id === folder.id);
      return existingIndex >= 0 ? current.slice(0, existingIndex + 1) : [...current, folder];
    });
  };
  const openSidebarFolder = (folder: ProjectFolder) => {
    setItemPageCount(1);
    setSelectedCategoryId(folder.category_id);
    setSelectedItem(folderDocumentItem(folder));
    setSelectedIds(new Set());
    setFolderTrail([folder]);
  };
  const navigateBreadcrumb = (index: number) => {
    setItemPageCount(1);
    setFolderTrail((current) => index < 0 ? [] : current.slice(0, index + 1));
    setSelectedItem(null);
    setSelectedIds(new Set());
  };
  const downloadItem = (item: DocumentItem) => {
    if (!item.document) return;
    setActionError(null);
    void downloadProjectDocument(projectId, item.document.id).then((download) => {
      triggerDocumentDownload(download, item.document?.title ?? "archivo");
    }).catch((error: unknown) => {
      setActionError(error instanceof Error ? error.message : "No se pudo descargar el documento.");
    });
  };
  const previewItem = (item: DocumentItem) => {
    const document = item.document;
    const kind = document?.current_revision.preview_kind;
    if (!document || !kind) return;
    setPreviewTarget({
      documentId: document.id,
      revisionId: document.current_revision.id,
      title: document.title,
      kind,
    });
  };
  const previewRevision = (revision: DocumentRevision) => {
    if (!selectedDocumentId || !selectedItem?.document || !revision.preview_kind) return;
    setPreviewTarget({
      documentId: selectedDocumentId,
      revisionId: revision.id,
      title: `${selectedItem.document.title} \u00b7 R${revision.revision_number}`,
      kind: revision.preview_kind,
    });
  };
  const closePreview = useCallback(() => setPreviewTarget(null), []);
  const downloadRevision = (revision: DocumentRevision) => {
    if (!selectedDocumentId || !selectedItem?.document) return;
    setActionError(null);
    void downloadProjectDocumentRevision(projectId, selectedDocumentId, revision.id).then((download) => {
      triggerDocumentDownload(download, selectedItem.document?.title ?? revision.original_filename);
    }).catch((error: unknown) => {
      setActionError(error instanceof Error ? error.message : "No se pudo descargar la revisi\u00f3n.");
    });
  };
  const saveSelectedDocument = (input: DocumentEditInput) => {
    if (!selectedDocumentId) return;
    setDetailError(null);
    saveDocument.mutate({ documentId: selectedDocumentId, input });
  };

  if (project.isLoading || categories.isLoading) {
    return <section className="page-stack"><LoadingBlock /></section>;
  }
  const error = project.error ?? categories.error ?? folders.error ?? (visibleItems.length ? null : itemError);
  if (error || !project.data) {
    return <section className="page-stack"><Feedback error={error ?? new Error("No se pudo cargar la obra.")} /></section>;
  }
  const isArchived = project.data.status === "archived" || project.data.archived_at !== null;
  const openFilePicker = () => {
    if (activeCategoryId) {
      filePickerCategoryRef.current = activeCategoryId;
      fileInputRef.current?.click();
      return;
    }
    pendingUploadFilesRef.current = null;
    setUploadDestinationCategoryId("");
    setUploadDestinationDialogOpen(true);
  };
  const openFolderDialog = () => {
    setFolderName("");
    setFolderCategoryId(activeCategoryId);
    createFolder.reset();
    setFolderDialogOpen(true);
  };
  const confirmUploadDestination = () => {
    if (!uploadDestinationCategoryId) return;
    const pendingFiles = pendingUploadFilesRef.current;
    setUploadDestinationDialogOpen(false);
    pendingUploadFilesRef.current = null;
    if (pendingFiles?.length) {
      queueFiles(pendingFiles, uploadDestinationCategoryId);
      return;
    }
    filePickerCategoryRef.current = uploadDestinationCategoryId;
    fileInputRef.current?.click();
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
            <button
              className="button ghost"
              type="button"
              onClick={() => {
                setActionError(null);
                setSelectedIds(new Set());
                setSelectedItem(null);
                setShowTrash((current) => !current);
              }}
            >
              {showTrash ? "Volver a archivos" : "Papelera"}
            </button>
            <button
              className="button ghost"
              type="button"
              onClick={() => {
                setActionError(null);
                setIncludeHistory(false);
                setDownloadAllDialogOpen(true);
              }}
            >
              Descargar toda la obra
            </button>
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
            const files = Array.from(event.currentTarget.files ?? []);
            const categoryId = filePickerCategoryRef.current ?? activeCategoryId;
            if (files.length && categoryId) queueFiles(files, categoryId);
            filePickerCategoryRef.current = null;
            event.currentTarget.value = "";
          }}
        />
      )}
      {actionError && !downloadAllDialogOpen && !moveDialogOpen ? (
        <p className="documents-action-error" role="alert">{actionError}</p>
      ) : null}
      {itemError && visibleItems.length ? (
        <p className="documents-action-error" role="alert">
          {itemError instanceof Error ? itemError.message : "No se pudo cargar la siguiente página de documentos."}
        </p>
      ) : null}
      {selectedVisibleItems.length ? (
        <section className="documents-selection-bar" aria-label="Acciones de la selección">
          <strong>{selectedVisibleItems.length} {selectedVisibleItems.length === 1 ? "seleccionado" : "seleccionados"}</strong>
          <button
            className="button ghost"
            type="button"
            onClick={() => {
              setActionError(null);
              downloadSelection.mutate();
            }}
            disabled={downloadSelection.isPending}
          >
            {downloadSelection.isPending ? "Preparando…" : "Descargar selección"}
          </button>
          {isArchived ? null : (
            <>
              <button className="button ghost" type="button" onClick={openMoveDialog}>Mover selección</button>
              <button
                className="button ghost danger"
                type="button"
                onClick={() => {
                  setActionError(null);
                  trashSelection.mutate();
                }}
                disabled={trashSelection.isPending}
              >
                {trashSelection.isPending ? "Enviando…" : "Enviar a papelera"}
              </button>
            </>
          )}
          <button className="text-button" type="button" onClick={() => setSelectedIds(new Set())}>Limpiar selección</button>
        </section>
      ) : null}
      {showTrash ? (
        <DocumentTrashView
          page={trashPage}
          isLoading={trash.isLoading}
          error={trash.error}
          hasMore={trash.hasNextPage}
          isLoadingMore={trash.isFetchingNextPage}
          canMutate={!isArchived}
          restorePendingId={restoreTrashItem.isPending ? itemId(restoreTrashItem.variables) : null}
          onRetry={() => void trash.refetch()}
          onLoadMore={() => void trash.fetchNextPage()}
          onRestore={(item) => {
            setActionError(null);
            restoreTrashItem.mutate(item);
          }}
          onPurge={async (item) => {
            setActionError(null);
            try {
              await purgeTrashItem.mutateAsync(item);
              return null;
            } catch (purgeError) {
              return purgeErrorMessage(purgeError);
            }
          }}
        />
      ) : (
      <div className="documents-shell">
        <DocumentSidebar
          categories={categories.data ?? []}
          folders={sidebarFolders}
          selectedCategoryId={selectedCategoryId}
          storage={itemsData.storage}
          onSelectCategory={selectCategory}
          onOpenFolder={openSidebarFolder}
        />
        <DocumentWorkspace
          items={visibleItems}
          isLoading={folders.isLoading || itemsLoading}
          hasMore={hasMoreItems}
          isLoadingMore={itemsLoadingMore}
          canUpload={!isArchived}
          view={view}
          selectedItemId={selectedItem?.folder?.id ?? selectedItem?.document?.id ?? null}
          selectedIds={selectedIds}
          folderTrail={folderTrail}
          onUpload={openFilePicker}
          onCreateFolder={openFolderDialog}
          onFiles={requestQueuedFiles}
          onOpenFolder={openFolder}
          onNavigateBreadcrumb={navigateBreadcrumb}
          onSelectItem={setSelectedItem}
          onTogglePage={togglePageSelection}
          onToggleSelection={toggleSelection}
          onViewChange={changeView}
          onLoadMore={() => setItemPageCount((count) => count + 1)}
        />
        <DocumentDetailPanel
          item={selectedItem}
          documentDetail={documentDetail.data}
          revisions={revisions.data}
          categories={categories.data}
          canEdit={!isArchived}
          isDocumentLoading={documentDetail.isLoading}
          documentLoadError={documentDetail.error}
          isHistoryLoading={revisions.isLoading}
          historyLoadError={revisions.error}
          isSaving={saveDocument.isPending}
          isUploadingRevision={uploadRevision.isPending}
          error={detailError}
          onSave={saveSelectedDocument}
          onDownload={downloadItem}
          onDownloadRevision={downloadRevision}
          onPreview={previewItem}
          onPreviewRevision={previewRevision}
          onUploadRevision={(file) => {
            if (selectedDocumentId) uploadRevision.mutate({ documentId: selectedDocumentId, file });
          }}
          onOpenFolder={openFolder}
        />
      </div>
      )}
      <UploadQueue items={uploadItems} onCancel={cancelUpload} onRetry={retryUpload} />
      {previewTarget ? <DocumentPreviewModal projectId={projectId} target={previewTarget} onClose={closePreview} /> : null}
      {uploadDestinationDialogOpen && !isArchived ? (
        <AccessibleDialog labelledBy="upload-destination-title" onClose={() => setUploadDestinationDialogOpen(false)}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              confirmUploadDestination();
            }}
          >
            <header>
              <p className="eyebrow">Destino de carga</p>
              <h2 id="upload-destination-title">Elegir categoría para subir</h2>
            </header>
            <p className="documents-dialog-copy">Selecciona dónde deben guardarse estos archivos antes de continuar.</p>
            <label className="field">
              <span>Categoría de destino</span>
              <select
                value={uploadDestinationCategoryId}
                onChange={(event) => setUploadDestinationCategoryId(event.currentTarget.value)}
              >
                <option value="">Elige una categoría</option>
                {(categories.data ?? []).map((category) => (
                  <option value={category.id} key={category.id}>{category.name}</option>
                ))}
              </select>
            </label>
            <footer>
              <button className="button ghost" type="button" onClick={() => setUploadDestinationDialogOpen(false)}>Cancelar</button>
              <button className="button primary" type="submit" disabled={!uploadDestinationCategoryId}>Continuar a archivos</button>
            </footer>
          </form>
        </AccessibleDialog>
      ) : null}
      {downloadAllDialogOpen ? (
        <AccessibleDialog labelledBy="download-all-title" onClose={() => {
          if (!downloadAll.isPending) setDownloadAllDialogOpen(false);
        }}>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                setActionError(null);
                downloadAll.mutate();
              }}
            >
              <header>
                <p className="eyebrow">Archivo ZIP</p>
                <h2 id="download-all-title">Descargar toda la obra</h2>
              </header>
              <p className="documents-dialog-copy">
                Tamaño actual estimado: <strong>{storageSizeLabel(itemsData.storage.used_bytes)}</strong>.
                El historial puede aumentar el tamaño final.
              </p>
              <label className="documents-check-option">
                <input
                  type="checkbox"
                  checked={includeHistory}
                  onChange={(event) => setIncludeHistory(event.currentTarget.checked)}
                />
                <span>Incluir historial de revisiones</span>
              </label>
              {actionError ? <p className="documents-inline-error" role="alert">{actionError}</p> : null}
              <footer>
                <button className="button ghost" type="button" onClick={() => setDownloadAllDialogOpen(false)}>Cancelar</button>
                <button className="button primary" type="submit" disabled={downloadAll.isPending}>
                  {downloadAll.isPending ? "Preparando…" : "Preparar descarga"}
                </button>
              </footer>
            </form>
        </AccessibleDialog>
      ) : null}
      {moveDialogOpen && !isArchived ? (
        <AccessibleDialog labelledBy="move-selection-title" onClose={() => {
          if (!moveSelection.isPending) setMoveDialogOpen(false);
        }}>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                setActionError(null);
                moveSelection.mutate();
              }}
            >
              <header>
                <p className="eyebrow">Cambiar ubicación</p>
                <h2 id="move-selection-title">Mover selección</h2>
              </header>
              <label className="field">
                <span>Categoría de destino</span>
                <select
                  value={moveCategoryId}
                  onChange={(event) => {
                    setMoveCategoryId(event.currentTarget.value);
                    setMoveFolderId("");
                  }}
                >
                  {(categories.data ?? []).map((category) => (
                    <option value={category.id} key={category.id}>{category.name}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Carpeta de destino</span>
                <select value={moveFolderId} onChange={(event) => setMoveFolderId(event.currentTarget.value)}>
                  <option value="">Raíz de la categoría</option>
                  {(moveFolders.data ?? []).filter((option) => (
                    !option.ancestorIds.some((id) => selectedPayload.folder_ids.includes(id))
                  )).map((option) => (
                    <option value={option.folder.id} key={option.folder.id}>{option.path}</option>
                  ))}
                </select>
              </label>
              {moveFolders.isLoading ? <p role="status">Leyendo árbol de carpetas…</p> : null}
              {moveFolders.error ? <Feedback error={moveFolders.error} /> : null}
              {actionError ? <p className="documents-inline-error" role="alert">{actionError}</p> : null}
              <footer>
                <button className="button ghost" type="button" onClick={() => setMoveDialogOpen(false)}>Cancelar</button>
                <button className="button primary" type="submit" disabled={!moveCategoryId || moveSelection.isPending}>
                  {moveSelection.isPending ? "Moviendo…" : "Guardar movimiento"}
                </button>
              </footer>
            </form>
        </AccessibleDialog>
      ) : null}
      {folderDialogOpen && !isArchived ? (
        <AccessibleDialog labelledBy="create-folder-title" onClose={() => {
          if (!createFolder.isPending) setFolderDialogOpen(false);
        }}>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const name = folderName.trim();
                if (name && folderCategoryId) createFolder.mutate({ name, categoryId: folderCategoryId });
              }}
            >
              <header>
                <p className="eyebrow">Organizar archivos</p>
                <h2 id="create-folder-title">Nueva carpeta</h2>
              </header>
              {!activeCategoryId ? (
                <label className="field">
                  <span>Categoría de la carpeta</span>
                  <select value={folderCategoryId} onChange={(event) => setFolderCategoryId(event.currentTarget.value)}>
                    <option value="">Elige una categoría</option>
                    {(categories.data ?? []).map((category) => (
                      <option value={category.id} key={category.id}>{category.name}</option>
                    ))}
                  </select>
                </label>
              ) : null}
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
                  disabled={!folderName.trim() || !folderCategoryId || createFolder.isPending}
                >
                  {createFolder.isPending ? "Creando…" : "Guardar carpeta"}
                </button>
              </footer>
            </form>
        </AccessibleDialog>
      ) : null}
    </section>
  );
}

export function ProjectFilesRoute() {
  const { projectId } = useParams();
  if (!projectId) return <Feedback error={new Error("No se indicó el proyecto.")} />;
  return <ProjectFilesPage projectId={projectId} />;
}
