import { useMemo, useState, type FormEvent } from "react";

import { api } from "../../shared/api";
import { humanRecordLabel } from "../../shared/recordLabels";
import {
  formatDecimal,
  formatUsd,
  normalizeDecimal,
  parseIntegerCents,
} from "../../shared/format";
import type { Apu, Budget, Unit } from "../../shared/types";
import { workClassifications as classificationCatalog } from "../../shared/catalogs";
import { Feedback } from "../../shared/components/Feedback";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { AuditTimeline } from "./AuditTimeline";
import { CostSummary } from "./CostSummary";

export function BudgetEditor({
  initialBudget,
  apus,
  units,
  onChanged,
}: {
  initialBudget: Budget;
  apus: Apu[];
  units: Unit[];
  onChanged: (updated: Budget) => void;
}) {
  const [budget, setBudget] = useState(initialBudget);
  const [mode, setMode] = useState<"section" | "item" | "adjustment" | null>(
    null,
  );
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const [itemSectionId, setItemSectionId] = useState("");
  const [selectedApuVersionId, setSelectedApuVersionId] = useState("");
  const publishedVersions = useMemo(
    () =>
      apus
        .filter((apu) => !apu.archived_at && (apu.scope === "general" || apu.project_id === budget.project_id))
        .flatMap((apu) =>
        (apu.versions ?? [])
          .filter((version) => version.status === "published")
          .map((version) => ({ apu, version })),
      ),
    [apus, budget.project_id],
  );
  const unitMap = new Map(units.map((unit) => [unit.id, unit]));
  const selectedSection = budget.sections.find((section) => section.id === itemSectionId) ?? budget.sections[0];
  const sectionApuVersions = publishedVersions.filter(({ apu }) => !selectedSection?.classification || apu.classification === selectedSection.classification);
  const selectedApu = sectionApuVersions.find(({ version }) => version.id === selectedApuVersionId);
  const apuVersionMap = new Map(publishedVersions.map((entry) => [entry.version.id, entry]));
  const locked = budget.status === "published";
  async function mutate(path: string, body: Record<string, unknown>) {
    setPending(true);
    setError(undefined);
    try {
      const updated = await api.post<Budget>(path, body);
      setBudget(updated);
      setMode(null);
      onChanged(updated);
      return updated;
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }
  function addSection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const classification = classificationCatalog.find((entry) => entry.value === data.get("classification"));
    if (!classification) return;
    void mutate(`/budgets/${budget.id}/sections`, {
      classification: classification.value,
      parent_id: null,
      row_version: budget.row_version,
    });
  }
  function addItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const sectionId = String(data.get("section_id"));
    const selected = publishedVersions.find(({ version }) => version.id === data.get("apu_version_id"));
    if (!selected) return;
    try {
      const [whole, fraction = ""] = normalizeDecimal(String(data.get("quantity"))).split(".");
      const quantity = `${whole}.${fraction.padEnd(6, "0")}`;
      void mutate(`/budgets/${budget.id}/sections/${sectionId}/items`, {
        code: selected.apu.code,
        description: selected.apu.name,
        quantity,
        apu_version_id: data.get("apu_version_id"),
        sort_order: 1,
        row_version: budget.row_version,
      });
    } catch (caught) {
      setError(caught);
    }
  }
  function addAdjustment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const kind = String(data.get("kind"));
    try {
      const rate =
        kind === "percentage"
          ? normalizeDecimal(String(data.get("rate")))
          : null;
      void mutate(`/budgets/${budget.id}/adjustments`, {
        name: data.get("name"),
        cost_type: data.get("cost_type"),
        kind,
        rate,
        fixed_cents:
          kind === "fixed"
            ? parseIntegerCents(String(data.get("fixed_cents")))
            : null,
        base: data.get("base"),
        sort_order: budget.adjustments.length + 1,
        row_version: budget.row_version,
      });
    } catch (caught) {
      setError(caught);
    }
  }
  async function download() {
    const response = await api.raw(`/budgets/${budget.id}/export.xlsx`);
    if (!response.ok) {
      setError(new Error("No se pudo generar el Excel."));
      return;
    }
    const blob = await response.blob();
    const filename =
      response.headers
        .get("content-disposition")
        ?.match(/filename="(.+)"/)?.[1] ?? "presupuesto.xlsx";
    const url = URL.createObjectURL(blob);
    const anchor = Object.assign(document.createElement("a"), {
      href: url,
      download: filename,
    });
    anchor.click();
    URL.revokeObjectURL(url);
  }
  return (
    <div className="budget-editor">
      <header className="editor-toolbar">
        <div>
          <span className="coordinate">
            {humanRecordLabel("Presupuesto", budget.display_number)} · Revisión {budget.revision_number}
          </span>
          <h2>{budget.name}</h2>
          <div className="status-line">
            <StatusBadge status={budget.status} />
            <span>Fecha base {budget.base_date}</span>
          </div>
        </div>
        <div className="toolbar-actions">
          {locked ? (
            <button
              className="button ghost"
              onClick={() =>
                void mutate(`/budgets/${budget.id}/duplicate`, {
                  reason: "Nueva revisión",
                })
              }
            >
              Nueva revisión
            </button>
          ) : (
            <button
              className="button copper"
              disabled={
                !budget.sections.some((section) => section.items.length) ||
                pending
              }
              onClick={() =>
                void mutate(`/budgets/${budget.id}/publish`, {
                  row_version: budget.row_version,
                  reason: "Publicación desde mesa técnica",
                })
              }
            >
              Publicar presupuesto
            </button>
          )}
          <button className="button primary" onClick={() => void download()}>
            Exportar Excel
          </button>
        </div>
      </header>
      <CostSummary budget={budget} />
      <Feedback error={error} />
      {!locked ? (
        <div className="budget-actions">
          <button onClick={() => setMode("section")}>+ Rubro</button>
          <button
            onClick={() => { setItemSectionId(budget.sections[0]?.id ?? ""); setSelectedApuVersionId(""); setMode("item"); }}
            disabled={budget.sections.length === 0}
          >
            + Partida
          </button>
          <button onClick={() => setMode("adjustment")}>+ Ajuste</button>
        </div>
      ) : null}
      {mode === "section" ? (
        <form className="component-form budget-form" onSubmit={addSection}>
          <label>
            Clasificación oficial
            <select name="classification" required defaultValue="">
              <option value="" disabled>Selecciona…</option>
              {classificationCatalog.map((classification) => (
                <option key={classification.value} value={classification.value} disabled={budget.sections.some((section) => section.classification === classification.value)}>
                  {classification.label}
                </option>
              ))}
            </select>
          </label>
          <button className="button primary">Guardar capítulo</button>
        </form>
      ) : null}
      {mode === "item" ? (
        <form
          className="component-form budget-form item-form"
          onSubmit={addItem}
        >
          <label>
            Rubro
            <select name="section_id" required value={selectedSection?.id ?? ""} onChange={(event) => { setItemSectionId(event.target.value); setSelectedApuVersionId(""); }}>
              {budget.sections.map((section) => (
                <option key={section.id} value={section.id}>
                  {section.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            APU publicado
            <select name="apu_version_id" required value={selectedApuVersionId} onChange={(event) => setSelectedApuVersionId(event.target.value)}>
              <option value="">Selecciona…</option>
              {sectionApuVersions.map(({ apu, version }) => (
                <option key={version.id} value={version.id}>
                  {humanRecordLabel("APU", apu.display_number)} · {apu.name} · Versión {version.version_number} · {formatUsd(version.unit_price_cents)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Descripción
            <input value={selectedApu?.apu.name ?? ""} readOnly placeholder="Selecciona un APU" />
          </label>
          <label>
            Unidad
            <input value={selectedApu ? unitMap.get(selectedApu.apu.output_unit_id)?.symbol ?? "" : ""} readOnly />
          </label>
          <label>
            Cantidad
            <input
              name="quantity"
              inputMode="decimal"
              defaultValue="1.000000"
              required
            />
          </label>
          <output className="item-price-preview" aria-live="polite">Precio unitario · {selectedApu ? formatUsd(selectedApu.version.unit_price_cents) : "—"}</output>
          <button className="button primary">Guardar partida</button>
        </form>
      ) : null}
      {mode === "adjustment" ? (
        <form className="component-form budget-form" onSubmit={addAdjustment}>
          <label>
            Nombre
            <input name="name" placeholder="Indirectos" required />
          </label>
          <label>
            Tipo
            <select name="kind">
              <option value="percentage">Porcentaje</option>
              <option value="fixed">Valor fijo</option>
            </select>
          </label>
          <label>
            Clasificación
            <select name="cost_type">
              <option value="indirect">Costo indirecto</option>
              <option value="tax">Impuesto</option>
            </select>
          </label>
          <label>
            Tasa decimal
            <input name="rate" defaultValue="0.120000" />
          </label>
          <label>
            Centavos fijos
            <input name="fixed_cents" type="number" defaultValue="0" />
          </label>
          <input name="base" type="hidden" value="direct" />
          <button className="button primary">Guardar ajuste</button>
        </form>
      ) : null}
      <div className="budget-body">
        <div className="budget-table">
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Rubro</th>
                  <th>Partida</th>
                  <th>Descripción</th>
                  <th>Unidad</th>
                  <th>Cantidad</th>
                  <th>P. unitario</th>
                  <th>Subtotal</th>
                </tr>
              </thead>
              <tbody>
                {budget.sections.flatMap((section) =>
                  section.items.length
                    ? section.items.map((item) => (
                        <tr key={item.id}>
                          <td>
                            <strong>{section.name}</strong>
                          </td>
                          <td>{apuVersionMap.has(item.apu_version_id) ? <a className="apu-source-link" href={`/apus?apu=${apuVersionMap.get(item.apu_version_id)!.apu.id}&version=${item.apu_version_id}`}>{humanRecordLabel("APU", apuVersionMap.get(item.apu_version_id)!.apu.display_number)} · Versión {apuVersionMap.get(item.apu_version_id)!.version.version_number}</a> : item.description}</td>
                          <td>{item.description}</td>
                          <td className="code-cell">
                            {unitMap.get(item.unit_id)?.symbol ?? "—"}
                          </td>
                          <td className="decimal-cell">
                            {formatDecimal(item.quantity)}
                          </td>
                          <td className="money-cell">
                            {formatUsd(item.unit_price_cents)}
                          </td>
                          <td className="money-cell total-cell">
                            {formatUsd(item.subtotal_cents)}
                          </td>
                        </tr>
                      ))
                    : [
                        <tr key={section.id}>
                          <td>{section.name}</td>
                          <td colSpan={6}>
                            <strong>{section.name}</strong>
                            <small>Rubro sin partidas.</small>
                          </td>
                        </tr>,
                      ],
                )}
                {budget.sections.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="empty-cell">
                      Crea un rubro para comenzar el presupuesto.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
          <div className="adjustment-ledger">
            {budget.adjustments.map((adjustment) => (
              <div key={adjustment.id}>
                <span>
                  {adjustment.name}
                  <small>
                    {adjustment.kind === "percentage"
                      ? `${formatDecimal(adjustment.rate)} sobre ${adjustment.base}`
                      : "valor fijo"}
                  </small>
                </span>
                <strong>{formatUsd(adjustment.amount_cents)}</strong>
              </div>
            ))}
          </div>
        </div>
        <AuditTimeline budgetId={budget.id} />
      </div>
    </div>
  );
}
