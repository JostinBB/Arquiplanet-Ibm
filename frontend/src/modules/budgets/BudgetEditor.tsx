import { useEffect, useMemo, useState, type FormEvent } from "react";

import { api } from "../../shared/api";
import {
  formatDecimal,
  formatUsd,
  normalizeDecimal,
} from "../../shared/format";
import type { Apu, ApuVersion, Budget, Unit } from "../../shared/types";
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
  useEffect(() => setBudget(initialBudget), [initialBudget]);
  const publishedVersions = useMemo(
    () =>
      apus.flatMap((apu) =>
        (apu.versions ?? [])
          .filter((version) => version.status === "published")
          .map((version) => ({ apu, version })),
      ),
    [apus],
  );
  const unitMap = new Map(units.map((unit) => [unit.id, unit]));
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
    void mutate(`/budgets/${budget.id}/sections`, {
      code: data.get("code"),
      name: data.get("name"),
      parent_id: data.get("parent_id") || null,
      sort_order: budget.sections.length + 1,
      row_version: budget.row_version,
    });
  }
  function addItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const sectionId = String(data.get("section_id"));
    try {
      const quantity = normalizeDecimal(String(data.get("quantity")));
      void mutate(`/budgets/${budget.id}/sections/${sectionId}/items`, {
        code: data.get("code"),
        description: data.get("description"),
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
        fixed_cents: kind === "fixed" ? Number(data.get("fixed_cents")) : null,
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
            {budget.code} / R{budget.revision_number}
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
            onClick={() => setMode("item")}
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
            Código
            <input name="code" placeholder="01" required />
          </label>
          <label>
            Nombre
            <input name="name" placeholder="Obra gris" required />
          </label>
          <label>
            Rubro padre
            <select name="parent_id">
              <option value="">Sin padre</option>
              {budget.sections.map((section) => (
                <option key={section.id} value={section.id}>
                  {section.code} — {section.name}
                </option>
              ))}
            </select>
          </label>
          <button className="button primary">Guardar rubro</button>
        </form>
      ) : null}
      {mode === "item" ? (
        <form
          className="component-form budget-form item-form"
          onSubmit={addItem}
        >
          <label>
            Rubro
            <select name="section_id" required>
              {budget.sections.map((section) => (
                <option key={section.id} value={section.id}>
                  {section.code} — {section.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Código
            <input name="code" placeholder="01.001" required />
          </label>
          <label>
            Descripción
            <input name="description" required />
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
          <label>
            APU publicado
            <select name="apu_version_id" required defaultValue="">
              <option value="">Selecciona…</option>
              {publishedVersions.map(({ apu, version }) => (
                <option key={version.id} value={version.id}>
                  {apu.code} V{version.version_number} —{" "}
                  {formatUsd(version.direct_cost_cents)}
                </option>
              ))}
            </select>
          </label>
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
                            <span className="code-cell">{section.code}</span>
                            <small>{section.name}</small>
                          </td>
                          <td className="code-cell">{item.code}</td>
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
                          <td className="code-cell">{section.code}</td>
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
