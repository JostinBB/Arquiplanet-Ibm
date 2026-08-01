import { formatUsd } from "../../shared/format";
import type { Budget } from "../../shared/types";

export function CostSummary({ budget }: { budget: Budget }) {
  let taxes = 0; let indirect = 0;
  for (const adjustment of budget.adjustments) {
    if (/iva|impuesto|tax/i.test(adjustment.name)) taxes += adjustment.amount_cents;
    else indirect += adjustment.amount_cents;
  }
  const cards = [["Costos directos", budget.direct_total_cents], ["Indirectos", indirect], ["Impuestos", taxes], ["Total estimado", budget.total_cents]] as const;
  return <section className="cost-summary" aria-label="Resumen de costos">{cards.map(([label, cents], index) => <article key={label} className={index === 3 ? "grand-total" : ""}><span>{label}</span><strong>{formatUsd(cents)}</strong><small>{index === 3 ? "USD · valor oficial" : "centavos sumados"}</small></article>)}</section>;
}
