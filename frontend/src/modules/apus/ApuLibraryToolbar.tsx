import type { Project, WorkClassification } from "../../shared/types";
import { workClassifications } from "../../shared/catalogs";
import { humanRecordLabel } from "../../shared/recordLabels";

export type LibraryContext = "general" | "project" | "other";

interface ApuLibraryToolbarProps {
  context: LibraryContext;
  projectId: string;
  classification: "" | WorkClassification;
  status: string;
  search: string;
  destinationId: string;
  projects: Project[];
  selectedCount: number;
  pending: boolean;
  onContextChange: (context: LibraryContext) => void;
  onProjectChange: (projectId: string) => void;
  onClassificationChange: (classification: "" | WorkClassification) => void;
  onStatusChange: (status: string) => void;
  onSearchChange: (search: string) => void;
  onDestinationChange: (projectId: string) => void;
  onCopy: () => void;
  onExport: () => void;
}

export function ApuLibraryToolbar(props: ApuLibraryToolbarProps) {
  const countLabel = `${props.selectedCount} APU${props.selectedCount === 1 ? "" : "s"}`;
  return (
    <section className="apu-library-toolbar" aria-label="Filtros y acciones de la biblioteca">
      <div className="library-context" role="group" aria-label="Origen de biblioteca">
        {(["general", "project", "other"] as const).map((value) => (
          <button
            key={value}
            type="button"
            className={props.context === value ? "active" : ""}
            aria-pressed={props.context === value}
            onClick={() => props.onContextChange(value)}
          >
            {value === "general" ? "General" : value === "project" ? "Proyecto" : "Otro proyecto"}
          </button>
        ))}
      </div>
      {props.context === "other" ? (
        <label>Proyecto de origen<select value={props.projectId} onChange={(event) => props.onProjectChange(event.target.value)}><option value="">Selecciona…</option>{props.projects.map((project) => <option key={project.id} value={project.id}>{humanRecordLabel("Proyecto", project.display_number)} · {project.name}</option>)}</select></label>
      ) : null}
      <div className="library-filters">
        <label>Buscar<input type="search" value={props.search} onChange={(event) => props.onSearchChange(event.target.value)} placeholder="Nombre del APU" /></label>
        <label>Clasificación<select value={props.classification} onChange={(event) => props.onClassificationChange(event.target.value as "" | WorkClassification)}><option value="">Todas</option>{workClassifications.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
        <label>Estado<select value={props.status} onChange={(event) => props.onStatusChange(event.target.value)}><option value="">Todos</option><option value="draft">Borrador</option><option value="published">Publicado</option><option value="archived">Archivado</option></select></label>
      </div>
      <div className="library-selection">
        <span>{countLabel} seleccionados</span>
        <label>Proyecto destino<select value={props.destinationId} onChange={(event) => props.onDestinationChange(event.target.value)}><option value="">Selecciona…</option>{props.projects.map((project) => <option key={project.id} value={project.id}>{humanRecordLabel("Proyecto", project.display_number)} · {project.name}</option>)}</select></label>
        <button type="button" className="button ghost" disabled={props.selectedCount === 0 || props.pending} onClick={props.onExport}>Exportar {countLabel}</button>
        <button type="button" className="button copper" disabled={props.selectedCount === 0 || !props.destinationId || props.pending} onClick={props.onCopy}>Copiar {countLabel}</button>
      </div>
    </section>
  );
}
