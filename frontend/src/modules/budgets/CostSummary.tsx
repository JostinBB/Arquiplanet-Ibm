import { formatUsd } from "../../shared/format";
import { workClassifications } from "../../shared/catalogs";
import type { Budget, WorkClassification } from "../../shared/types";

export const classificationCatalog = workClassifications;

export function CostSummary({ budget }: { budget: Budget }) {
  let taxes = 0; let indirect = 0;
  for (const adjustment of budget.adjustments) {
    if (adjustment.cost_type === "tax") taxes += adjustment.amount_cents;
    else indirect += adjustment.amount_cents;
  }
  const cards = [["Costos directos", budget.direct_total_cents], ["Indirectos", indirect], ["Impuestos", taxes], ["Total estimado", budget.total_cents]] as const;
  const classifiedTotals = new Map<WorkClassification, number>();
  for (const section of budget.sections) {
    if (!section.classification) continue;
    const sectionTotal = section.items.reduce((total, item) => total + item.subtotal_cents, 0);
    classifiedTotals.set(section.classification, (classifiedTotals.get(section.classification) ?? 0) + sectionTotal);
  }
  return <>
    <section className="cost-summary" aria-label="Resumen de costos">{cards.map(([label, cents], index) => <article key={label} className={index === 3 ? "grand-total" : ""}><span>{label}</span><strong>{formatUsd(cents)}</strong><small>{index === 3 ? "USD · valor oficial" : "centavos sumados"}</small></article>)}</section>
    {classifiedTotals.size ? <section className="classification-summary" aria-labelledby="classification-summary-title">
      <div><span className="coordinate">PRES / CAP</span><h3 id="classification-summary-title">Resumen por clasificación</h3></div>
      <div className="classification-summary-grid">{classificationCatalog.filter(({ value }) => classifiedTotals.has(value)).map(({ value, code, label }) => <article key={value}><span><small>{code}</small>{label}</span><strong>{formatUsd(classifiedTotals.get(value) ?? 0)}</strong></article>)}</div>
    </section> : null}
  </>;
}
