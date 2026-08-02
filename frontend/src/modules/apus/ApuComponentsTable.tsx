import { formatDecimal, formatUsd } from "../../shared/format";
import type { ApuComponent, Resource, ResourceCategory, Unit } from "../../shared/types";

const groups: { category: ResourceCategory; label: string; hourly: boolean }[] = [
  { category: "equipment", label: "Equipo", hourly: true },
  { category: "labor", label: "Mano de obra", hourly: true },
  { category: "material", label: "Materiales", hourly: false },
  { category: "transport", label: "Transporte", hourly: false },
  { category: "auxiliary", label: "Auxiliares", hourly: false },
];

function multiplyCentsByDecimal(cents: number, value: string): number {
  const match = value.trim().replace(",", ".").match(/^([+-]?)(\d+)(?:\.(\d+))?$/);
  if (!match) return 0;
  const fraction = match[3] ?? "";
  const scale = 10n ** BigInt(fraction.length);
  const factor = BigInt(`${match[2]}${fraction}`) * (match[1] === "-" ? -1n : 1n);
  const product = BigInt(cents) * factor;
  const sign = product < 0n ? -1n : 1n;
  const rounded = ((product < 0n ? -product : product) + scale / 2n) / scale;
  return Number(rounded * sign);
}

export function ApuComponentsTable({ components, resources, units }: { components: ApuComponent[]; resources: Resource[]; units: Unit[] }) {
  const resourceMap = new Map(resources.map((resource) => [resource.id, resource]));
  const unitMap = new Map(units.map((unit) => [unit.id, unit]));

  if (components.length === 0) return <div className="empty-cell">Agrega materiales, mano de obra o equipos para calcular el APU.</div>;

  return <div className="apu-component-groups">{groups.map((group) => {
    const rows = components.filter((component) => resourceMap.get(component.resource_id)?.category === group.category);
    if (rows.length === 0) return null;
    return <section key={group.category} className="component-category" aria-labelledby={`component-${group.category}`}>
      <header><h3 id={`component-${group.category}`}>{group.label}</h3><span>{rows.length} partida{rows.length === 1 ? "" : "s"}</span></header>
      <div className="table-scroll"><table className="technical-table"><thead><tr><th>Recurso</th>{group.hourly ? <><th>Cantidad</th><th>Tarifa</th><th>Costo/hora</th><th>Rendimiento</th><th>Total</th></> : <><th>Unidad</th><th>Cantidad</th><th>Precio</th><th>Total</th></>}</tr></thead><tbody>{rows.map((component) => {
        const resource = resourceMap.get(component.resource_id);
        const unit = resource ? unitMap.get(resource.unit_id) : undefined;
        const hourlyCostCents = multiplyCentsByDecimal(component.unit_price_cents, component.input_quantity);
        return <tr key={component.id}><td><strong>{resource?.name ?? component.resource_id}</strong><small>{resource?.code}</small></td>{group.hourly ? <><td className="decimal-cell">{formatDecimal(component.input_quantity)}</td><td className="money-cell">{formatUsd(component.unit_price_cents)}</td><td className="money-cell">{formatUsd(hourlyCostCents)}</td><td className="decimal-cell">{formatDecimal(component.performance)}</td><td className="money-cell total-cell">{formatUsd(component.subtotal_cents)}</td></> : <><td className="code-cell">{unit?.symbol ?? "—"}</td><td className="decimal-cell">{formatDecimal(component.input_quantity)}</td><td className="money-cell">{formatUsd(component.unit_price_cents)}</td><td className="money-cell total-cell">{formatUsd(component.subtotal_cents)}</td></>}</tr>;
      })}</tbody></table></div>
    </section>;
  })}</div>;
}
