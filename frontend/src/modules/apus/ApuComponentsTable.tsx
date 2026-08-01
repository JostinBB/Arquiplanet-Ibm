import { formatDecimal, formatUsd } from "../../shared/format";
import type { ApuComponent, Resource, Unit } from "../../shared/types";

export function ApuComponentsTable({ components, resources, units }: { components: ApuComponent[]; resources: Resource[]; units: Unit[] }) {
  const resourceMap = new Map(resources.map((resource) => [resource.id, resource]));
  const unitMap = new Map(units.map((unit) => [unit.id, unit]));
  return <div className="table-scroll"><table className="technical-table"><thead><tr><th>Recurso</th><th>Unidad</th><th>Precio</th><th>Coeficiente</th><th>Desperdicio</th><th>Rendimiento</th><th>Subtotal</th></tr></thead><tbody>
    {components.map((component) => { const resource = resourceMap.get(component.resource_id); return <tr key={component.id}><td><strong>{resource?.name ?? component.resource_id}</strong><small>{resource?.code}</small></td><td className="code-cell">{resource ? unitMap.get(resource.unit_id)?.symbol : "—"}</td><td className="money-cell">{formatUsd(component.unit_price_cents)}</td><td className="decimal-cell">{formatDecimal(component.consumption_coefficient)}</td><td className="decimal-cell">{formatDecimal(component.waste_rate)}</td><td className="decimal-cell">{formatDecimal(component.performance)}</td><td className="money-cell total-cell">{formatUsd(component.subtotal_cents)}</td></tr>; })}
    {components.length === 0 ? <tr><td colSpan={7} className="empty-cell">Agrega materiales, mano de obra o equipos para calcular el APU.</td></tr> : null}
  </tbody></table></div>;
}
