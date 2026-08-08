import type { InventoryBalance } from "../../shared/types";
import { EmptyRows, LoadingBlock } from "../../shared/components/Feedback";

const policyLabel = { stockable: "Almacenable", returnable: "Retornable", non_stock: "No almacenable" } as const;

export function BalanceTable({ balances, isLoading }: { balances?: InventoryBalance[]; isLoading: boolean }) {
  if (isLoading) return <LoadingBlock />;
  if (!balances?.length) return <EmptyRows>No hay existencias para este alcance. Registra una entrada o cambia el alcance.</EmptyRows>;

  return <div className="table-scroll"><table className="inventory-table"><thead><tr><th>Recurso</th><th>Bodega</th><th>Uso</th><th className="decimal-cell">Disponible</th></tr></thead><tbody>{balances.map((balance) => <tr key={`${balance.warehouse_id}-${balance.resource_id}`}><td><strong>{balance.resource_name}</strong></td><td>{balance.warehouse_name}</td><td><span className={`inventory-policy ${balance.inventory_policy}`}>{policyLabel[balance.inventory_policy]}</span></td><td className="decimal-cell"><strong>{balance.quantity.replace(".", ",")} {balance.unit_symbol}</strong></td></tr>)}</tbody></table></div>;
}
