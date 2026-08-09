import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { normalizeDecimal, parseIntegerCents, todayIso } from "../../shared/format";
import type { Budget, InventoryDocument, InventoryDocumentType, Project, Resource, Warehouse } from "../../shared/types";
import { Feedback } from "../../shared/components/Feedback";

type MovementAction = "receipt" | "transfer" | "consumption" | "return";
const actionCopy: Record<MovementAction, { title: string; type: InventoryDocumentType; paired: boolean }> = {
  receipt: { title: "Registrar entrada", type: "receipt", paired: false },
  transfer: { title: "Enviar a obra", type: "transfer", paired: true },
  consumption: { title: "Registrar consumo", type: "consumption", paired: false },
  return: { title: "Registrar devolución", type: "return", paired: true },
};

export function MovementForm({ action, resources, warehouses, projects, initialProjectId, onClose }: { action: MovementAction; resources: Resource[]; warehouses: Warehouse[]; projects: Project[]; initialProjectId: string; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [quantityError, setQuantityError] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);
  const copy = actionCopy[action];
  const usableResources = resources.filter((resource) => resource.inventory_policy !== "non_stock");
  const budgets = useQuery({
    queryKey: ["inventory-consumption-budgets", selectedProjectId],
    queryFn: () => api.get<Budget[]>(`/budgets?project_id=${encodeURIComponent(selectedProjectId)}`),
    enabled: action === "consumption" && Boolean(selectedProjectId),
  });
  const publishedBudgets = (budgets.data ?? []).filter((budget) => budget.status === "published");
  const createDraft = useMutation({
    mutationFn: async (body: FormData) => {
      const quantity = normalizeDecimal(String(body.get("quantity")));
      const sourceWarehouseId = String(body.get("source_warehouse_id"));
      const destinationWarehouseId = String(body.get("destination_warehouse_id"));
      const document = {
        document_type: copy.type, project_id: body.get("project_id") || null, occurred_on: body.get("occurred_on"),
        reference: body.get("reference") || null, responsible: body.get("responsible"), reason: body.get("reason") || null,
      };
      const common = {
        resource_id: body.get("resource_id"),
        unit_cost_cents: body.get("unit_cost_cents")
          ? parseIntegerCents(String(body.get("unit_cost_cents")))
          : null,
        notes: body.get("notes") || null,
        ...(action === "consumption" ? { budget_item_id: body.get("budget_item_id") || null } : {}),
      };
      const movements = copy.paired
        ? [{ ...common, warehouse_id: sourceWarehouseId, quantity_delta: `-${quantity}` }, { ...common, warehouse_id: destinationWarehouseId, quantity_delta: quantity }]
        : [{ ...common, warehouse_id: sourceWarehouseId, quantity_delta: action === "consumption" ? `-${quantity}` : quantity }];
      return api.post<InventoryDocument>("/inventory/documents/with-movements", { document, movements: movements.map((movement, sort_order) => ({ ...movement, sort_order })) });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["inventory-documents"] });
      onClose();
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuantityError(null);
    const form = new FormData(event.currentTarget);
    if (copy.paired && form.get("source_warehouse_id") === form.get("destination_warehouse_id")) {
      setQuantityError("La bodega de salida y llegada deben ser distintas.");
      return;
    }
    createDraft.mutate(form);
  }

  return <form className="editor-panel inventory-form" aria-label={copy.title} onSubmit={submit}>
    <div className="panel-title"><span>Nuevo borrador</span><h2>{copy.title}</h2></div>
    <label>Recurso<select name="resource_id" required defaultValue=""><option value="" disabled>Selecciona un recurso</option>{usableResources.map((resource) => <option key={resource.id} value={resource.id}>{resource.name}</option>)}</select><small className="field-helper">Solo se muestran recursos almacenables o retornables.</small></label>
    <label>Obra<select name="project_id" value={selectedProjectId} onChange={(event) => setSelectedProjectId(event.target.value)}><option value="">Sin obra específica</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
    {action === "consumption" ? <label>Partida del presupuesto<select name="budget_item_id" defaultValue="" disabled={!selectedProjectId || budgets.isLoading || budgets.isError}><option value="">Sin partida específica</option>{publishedBudgets.flatMap((budget) => budget.sections.map((section) => <optgroup key={`${budget.id}:${section.id}`} label={`${budget.name} · ${section.name}`}>{section.items.map((item) => <option key={item.id} value={item.id}>{item.description}</option>)}</optgroup>))}</select><small className="field-helper">Opcional. Solo aparecen partidas de presupuestos publicados de la obra.</small></label> : null}
    {action === "consumption" && budgets.error ? <div className="inventory-query-error span-2" role="alert"><span>No se pudieron cargar las partidas publicadas.</span><button type="button" className="button ghost" onClick={() => void budgets.refetch()}>Reintentar partidas</button></div> : null}
    <label>{copy.paired ? "Bodega de salida" : "Bodega"}<select name="source_warehouse_id" required defaultValue=""><option value="" disabled>Selecciona una bodega</option>{warehouses.map((warehouse) => <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>)}</select></label>
    {copy.paired ? <label>Bodega de llegada<select name="destination_warehouse_id" required defaultValue=""><option value="" disabled>Selecciona otra bodega</option>{warehouses.map((warehouse) => <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>)}</select></label> : null}
    <label>Cantidad<input name="quantity" required inputMode="decimal" placeholder="0,000000" /></label>
    <label>Fecha<input name="occurred_on" type="date" required defaultValue={todayIso()} /></label>
    <label>Responsable<input name="responsible" required placeholder="Responsable de bodega" /></label>
    <label>Referencia<input name="reference" placeholder="Guía, factura o acta" /></label>
    <label>Valor unitario en centavos<input name="unit_cost_cents" inputMode="numeric" min="0" type="number" placeholder="Opcional" /></label>
    <label className="span-2">Notas<textarea name="notes" rows={2} placeholder="Dato útil para la obra" /></label>
    {action.startsWith("return") ? <label className="span-2">Motivo<textarea name="reason" rows={2} placeholder="Explica la devolución" /></label> : null}
    {quantityError ? <Feedback error={new Error(quantityError)} /> : null}<Feedback error={createDraft.error} />
    <div className="form-actions span-2"><button className="button ghost" type="button" onClick={onClose}>Cancelar</button><button className="button primary" disabled={createDraft.isPending}>{createDraft.isPending ? "Guardando…" : "Guardar borrador"}</button></div>
  </form>;
}
