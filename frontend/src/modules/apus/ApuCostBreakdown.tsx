import { useState, type FormEvent } from "react";

import { api } from "../../shared/api";
import { formatUsd, normalizeDecimal, parseUsdCents } from "../../shared/format";
import type { ApuVersion, ResourceCategory } from "../../shared/types";
import { Feedback } from "../../shared/components/Feedback";
import { Formula } from "../../shared/components/Formula";

const subtotalCards: { category: ResourceCategory; label: string }[] = [
  { category: "equipment", label: "Equipo" },
  { category: "labor", label: "Mano de obra" },
  { category: "material", label: "Materiales" },
  { category: "transport", label: "Transporte" },
];

function centsAsDollars(cents: number) {
  const absolute = Math.abs(cents);
  return `${cents < 0 ? "-" : ""}${Math.floor(absolute / 100)},${String(absolute % 100).padStart(2, "0")}`;
}

function percentLabel(rate: string) {
  const match = rate.trim().replace(",", ".").match(/^([+-]?)(\d+)(?:\.(\d+))?$/);
  if (!match) return rate;
  const fraction = (match[3] ?? "").padEnd(6, "0").slice(0, 6);
  const scaled = BigInt(`${match[2]}${fraction}`) * 100n;
  const integer = scaled / 1_000_000n;
  const decimals = String(scaled % 1_000_000n).padStart(6, "0").replace(/0+$/, "");
  return `${match[1] === "-" ? "-" : ""}${integer}${decimals ? `,${decimals}` : ""}`;
}

export function ApuCostBreakdown({ apuId, version, locked, onUpdated }: { apuId: string; version: ApuVersion; locked: boolean; onUpdated: (version: ApuVersion) => void }) {
  const [rate, setRate] = useState(version.indirect_rate);
  const [other, setOther] = useState(() => centsAsDollars(version.other_indirect_cents));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();

  async function updateCosts(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(undefined);
    try {
      const updated = await api.patch<ApuVersion>(`/apus/${apuId}/versions/${version.id}`, {
        indirect_rate: normalizeDecimal(rate),
        other_indirect_cents: parseUsdCents(other),
        row_version: version.row_version,
      });
      onUpdated(updated);
    } catch (caught) {
      setError(caught);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="apu-cost-breakdown" aria-label="Desglose del precio unitario">
      <div className="category-subtotals">
        {subtotalCards.map(({ category, label }) => <article key={category} data-testid={`subtotal-${category}`}><span>{label}</span><strong>{formatUsd(version.category_subtotals_cents[category] ?? 0)}</strong></article>)}
      </div>
      {!locked ? <form className="apu-cost-controls" onSubmit={updateCosts}>
        <label>Tasa de indirectos<input aria-label="Tasa de indirectos" value={rate} inputMode="decimal" onChange={(event) => setRate(event.target.value)} /></label>
        <label>Otros indirectos USD<input aria-label="Otros indirectos USD" value={other} inputMode="decimal" onChange={(event) => setOther(event.target.value)} /></label>
        <button className="button ghost" disabled={pending}>Actualizar cálculo</button>
        <Feedback error={error} />
      </form> : null}
      <div className="apu-price-ledger">
        <article data-testid="direct-cost"><span>Costo directo</span><strong>{formatUsd(version.direct_cost_cents)}</strong><Formula expression="C_D=\\sum C_i" label="Fórmula del costo directo" /></article>
        <article data-testid="indirect-cost"><span>Indirectos {percentLabel(version.indirect_rate)}%</span><strong>{formatUsd(version.indirect_cost_cents)}</strong><Formula expression="C_I=C_D\\times i" label="Fórmula de costos indirectos" /></article>
        <article><span>Otros indirectos</span><strong>{formatUsd(version.other_indirect_cents)}</strong></article>
        <article className="grand-total" data-testid="apu-unit-price"><span>Precio unitario del APU</span><strong>{formatUsd(version.unit_price_cents)}</strong><Formula expression="P_U=C_D+C_I+C_O" label="Fórmula del precio unitario" /></article>
      </div>
    </section>
  );
}
