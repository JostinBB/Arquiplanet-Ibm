import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { formatUsd, normalizeDecimal } from "../../shared/format";
import type {
  Apu,
  ApuVersion,
  Resource,
  ResourcePrice,
  Unit,
} from "../../shared/types";
import { Feedback } from "../../shared/components/Feedback";
import { Formula } from "../../shared/components/Formula";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { ApuCostBreakdown } from "./ApuCostBreakdown";
import { ApuComponentsTable } from "./ApuComponentsTable";

export function ApuEditor({
  initialApu,
  initialVersionId,
  resources,
  units,
  onChanged,
}: {
  initialApu: Apu;
  initialVersionId?: string;
  resources: Resource[];
  units: Unit[];
  onChanged: () => void;
}) {
  const [apu, setApu] = useState(initialApu);
  const [preferredVersionId, setPreferredVersionId] = useState(initialVersionId);
  const [resourceId, setResourceId] = useState("");
  const [showComponent, setShowComponent] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    setApu(initialApu);
    setPreferredVersionId(initialVersionId);
  }, [initialApu, initialVersionId]);
  const version = useMemo(
    () =>
      [...(apu.versions ?? [])].sort(
        (a, b) => b.version_number - a.version_number,
      ).find((candidate) => candidate.id === preferredVersionId) ?? [...(apu.versions ?? [])].sort(
        (a, b) => b.version_number - a.version_number,
      )[0],
    [apu, preferredVersionId],
  );
  const prices = useQuery({
    queryKey: ["resource-prices", resourceId],
    queryFn: () => api.get<ResourcePrice[]>(`/resources/${resourceId}/prices`),
    enabled: Boolean(resourceId),
  });
  const locked = version.status === "published";
  const selectedResource = resources.find((resource) => resource.id === resourceId);
  const validPrices = (prices.data ?? []).filter(
    (price) =>
      price.valid_from <= version.base_date &&
      (!price.valid_to || price.valid_to >= version.base_date),
  );

  function replaceVersion(updated: ApuVersion) {
    setApu((current) => ({
      ...current,
      status: updated.status,
      versions: current.versions?.map((item) =>
        item.id === updated.id ? updated : item,
      ),
    }));
  }
  async function publish() {
    setPending(true);
    setError(undefined);
    try {
      const updated = await api.post<ApuVersion>(
        `/apus/${apu.id}/versions/${version.id}/publish`,
        { row_version: version.row_version },
      );
      replaceVersion(updated);
      onChanged();
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }
  async function duplicate() {
    setPending(true);
    setError(undefined);
    try {
      const draft = await api.post<ApuVersion>(
        `/apus/${apu.id}/versions/${version.id}/duplicate`,
        { reason: "Nueva revisión desde la mesa técnica" },
      );
      setApu((current) => ({
        ...current,
        status: "draft",
        versions: [...(current.versions ?? []), draft],
      }));
      setPreferredVersionId(draft.id);
      onChanged();
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }
  async function addComponent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(undefined);
    const data = new FormData(event.currentTarget);
    try {
      const updated = await api.post<Apu>(
        `/apus/${apu.id}/versions/${version.id}/components`,
        {
          resource_id: data.get("resource_id"),
          resource_price_id: data.get("resource_price_id"),
          input_quantity: normalizeDecimal(String(data.get("quantity"))),
          waste_rate: normalizeDecimal(
            String(data.get("waste_rate") || "0.000000"),
          ),
          performance: data.get("performance")
            ? normalizeDecimal(String(data.get("performance")))
            : null,
          sort_order: version.components.length + 1,
          row_version: version.row_version,
        },
      );
      setApu(updated);
      setShowComponent(false);
      setResourceId("");
      onChanged();
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="apu-editor">
      <header className="editor-toolbar">
        <div>
          <span className="coordinate">
            {apu.code} / V{version.version_number}
          </span>
          <h2>{apu.name}</h2>
          <div className="status-line">
            <StatusBadge status={version.status} />
            <span>Fecha base {version.base_date}</span>
          </div>
        </div>
        <div className="toolbar-actions">
          {locked ? (
            <button
              className="button ghost"
              onClick={duplicate}
              disabled={pending}
            >
              Nueva versión
            </button>
          ) : (
            <button
              className="button copper"
              onClick={publish}
              disabled={pending || version.components.length === 0}
            >
              Publicar APU
            </button>
          )}
          <button
            className="button primary"
            onClick={() => setShowComponent((value) => !value)}
            disabled={locked}
          >
            Agregar componente
          </button>
        </div>
      </header>
      <Feedback error={error} />
      {showComponent && !locked ? (
        <form className="component-form" onSubmit={addComponent}>
          <label>
            Recurso
            <select
              name="resource_id"
              value={resourceId}
              onChange={(event) => setResourceId(event.target.value)}
              required
            >
              <option value="">Selecciona…</option>
              {resources.map((resource) => (
                <option key={resource.id} value={resource.id}>
                  {resource.code} — {resource.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Registro de precio
            <select name="resource_price_id" required defaultValue="">
              <option value="">Selecciona…</option>
              {validPrices.map((price) => (
                <option key={price.id} value={price.id}>
                  {formatUsd(price.amount_cents)} — {price.source} (
                  {price.captured_at})
                </option>
              ))}
            </select>
          </label>
          <label>
            Cantidad
            <input
              name="quantity"
              inputMode="decimal"
              defaultValue="1.000000"
              required
            />
            {selectedResource ? <Formula
              expression={selectedResource.category === "equipment" || selectedResource.category === "labor" ? "C=q\\times t\\times r\\times(1+d)" : "C=q\\times p\\times(1+d)"}
              label={selectedResource.category === "equipment" || selectedResource.category === "labor" ? "Fórmula de equipo o mano de obra" : "Fórmula de material o transporte"}
            /> : null}
          </label>
          <label>
            Desperdicio
            <input
              name="waste_rate"
              inputMode="decimal"
              defaultValue="0.000000"
            />
          </label>
          <label>
            Rendimiento
            <input
              name="performance"
              inputMode="decimal"
              placeholder="Opcional"
            />
          </label>
          <button className="button primary" disabled={pending}>
            Guardar componente
          </button>
        </form>
      ) : null}
      <ApuComponentsTable
        components={version.components}
        resources={resources}
        units={units}
      />
      <ApuCostBreakdown
        key={`${version.id}-${version.row_version}`}
        apuId={apu.id}
        version={version}
        locked={locked}
        onUpdated={(updated) => { replaceVersion(updated); onChanged(); }}
      />
    </div>
  );
}
