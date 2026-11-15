import type { DocumentCategory, ProjectFolder, ProjectStorageSummary } from "../../shared/types";

export function DocumentSidebar({
  categories,
  folders,
  selectedCategoryId,
  storage,
  onSelectCategory,
  onOpenFolder,
}: {
  categories: DocumentCategory[];
  folders: ProjectFolder[];
  selectedCategoryId: string | null;
  storage: ProjectStorageSummary;
  onSelectCategory: (categoryId: string | null) => void;
  onOpenFolder: (folder: ProjectFolder) => void;
}) {
  return (
    <aside className="documents-sidebar" aria-label="Explorar archivos">
      <div className="documents-sidebar-section">
        <p className="documents-sidebar-label">Categorías</p>
        <button
          type="button"
          className="documents-nav-button"
          aria-pressed={selectedCategoryId === null}
          onClick={() => onSelectCategory(null)}
        >
          <span>Todo</span>
          <strong>{categories.reduce((total, category) => total + category.document_count, 0)}</strong>
        </button>
        {categories.map((category) => (
          <button
            type="button"
            className="documents-nav-button"
            aria-pressed={selectedCategoryId === category.id}
            onClick={() => onSelectCategory(category.id)}
            key={category.id}
          >
            <span>{category.name}</span>
            <strong>{category.document_count}</strong>
          </button>
        ))}
      </div>

      <div className="documents-sidebar-section">
        <p className="documents-sidebar-label">Carpetas</p>
        {folders.length ? folders.map((folder) => (
          <button className="documents-folder-link" type="button" onClick={() => onOpenFolder(folder)} key={folder.id}>
            <span aria-hidden="true">□</span>
            <span title={folder.name}>{folder.name}</span>
          </button>
        )) : <p className="documents-sidebar-empty">Sin carpetas en esta categoría.</p>}
      </div>

      <div className="documents-storage" aria-label="Uso documental">
        <span>Uso local</span>
        <strong>{storage.document_count} archivos</strong>
        <small>{storage.deleted_count} en papelera</small>
      </div>
    </aside>
  );
}
