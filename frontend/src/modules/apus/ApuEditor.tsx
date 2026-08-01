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
import { StatusBadge } from "../../shared/components/StatusBadge";
import { ApuComponentsTable } from "./ApuComponentsTable";

export function ApuEditor({
  initialApu,
  resources,
  units,
  onChanged,
}: {
  initialApu: Apu;
  resources: Resource[];
  units: Unit[];
  onChanged: () => void;
}) {
  const [apu, setApu] = useState(initialApu);
  const [resourceId, setResourceId] = useState("");
  const [showComponent, setShowComponent] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  useEffect(() => setApu(initialApu), [initialApu]);
  const version = useMemo(
    () =>
      [...(apu.versions ?? [])].sort(
        (a, b) => b.version_number - a.version_number,
      )[0],
    [apu],
  );
  const prices = useQuery({
    queryKey: ["resource-prices", resourceId],
    queryFn: () => api.get<ResourcePrice[]>(`/resources/${resourceId}/prices`),
    enabled: Boolean(resourceId),
  });
  const locked = version.status === "published";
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
          consumption_coefficient: normalizeDecimal(
            String(data.get("coefficient")),
          ),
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
            Coeficiente
            <input
              name="coefficient"
              inputMode="decimal"
              defaultValue="1.000000"
              required
            />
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
      <div className="apu-total">
        <span>Costo directo unitario</span>
        <strong>{formatUsd(version.direct_cost_cents)}</strong>
        <small>resultado oficial en centavos</small>
      </div>
      <ApuComponentsTable
        components={version.components}
        resources={resources}
        units={units}
      />
    </div>
  );
}
