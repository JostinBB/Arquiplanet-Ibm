export type WorkClassification =
  | "preliminares"
  | "drenes_subdrenes"
  | "hidrosanitarias"
  | "cimentacion"
  | "estructura_metalica"
  | "mamposteria"
  | "acabados"
  | "electrico"
  | "exteriores";

export type ApuScope = "general" | "project";
export type ResourceCategory =
  | "material"
  | "labor"
  | "equipment"
  | "transport"
  | "auxiliary";
export type InventoryPolicy = "stockable" | "returnable" | "non_stock";
export type InventoryDocumentType = "receipt" | "transfer" | "consumption" | "return" | "adjustment_in" | "adjustment_out" | "reversal";

export interface Project {
  id: string; display_number: number; code: string; name: string; description: string | null; country: string;
  province: string; canton: string; parish: string | null; address: string | null;
  currency: string; base_date: string; default_indirect_rate: string; default_tax_rate: string;
  status: string; archived_at: string | null;
}

export interface Unit {
  id: string; code: string; name: string; symbol: string; dimension: string;
  display_precision: number; archived_at: string | null;
}

export interface Resource {
  id: string; display_number: number; code: string; name: string; category: ResourceCategory; unit_id: string;
  inventory_policy?: InventoryPolicy;
  description: string | null; classification_code: string | null; archived_at: string | null;
}

export interface Warehouse {
  id: string; display_number: number; code: string; name: string; canton_id: string; parish_id: string | null;
  address: string | null; project_ids: string[]; default_project_id: string | null; row_version: number;
  archived_at: string | null; created_at: string; updated_at: string;
}

export interface InventoryBalance {
  warehouse_id: string; warehouse_name: string; resource_id: string; resource_name: string; unit_symbol: string;
  inventory_policy: InventoryPolicy; project_ids: string[]; quantity: string;
}

export interface InventoryMovement {
  id: string; document_id: string; warehouse_id: string; resource_id: string; budget_item_id: string | null;
  quantity_delta: string; unit_cost_cents: number | null; total_cost_cents: number | null; notes: string | null;
  sort_order: number; created_at: string;
}

export interface InventoryDocument {
  id: string; display_number: number; document_type: InventoryDocumentType; status: "draft" | "posted" | "reversed";
  project_id: string | null; occurred_on: string; reference: string | null; responsible: string; reason: string | null;
  reverses_document_id: string | null; posted_at: string | null; row_version: number; created_at: string; updated_at: string;
  movements: InventoryMovement[];
}

export interface ResourcePrice {
  id: string; resource_id: string; amount_cents: number; source: string; supplier: string | null;
  country: string; province: string | null; canton: string | null; parish: string | null;
  captured_at: string; valid_from: string; valid_to: string | null; tax_included: boolean;
  tax_rate: string | null; notes: string | null;
}

export interface ApuComponent {
  id: string; resource_id: string; resource_price_id: string; input_quantity: string; consumption_coefficient: string;
  waste_rate: string; performance: string | null; sort_order: number; unit_price_cents: number;
  subtotal_cents: number;
}

export interface ApuVersion {
  id: string; apu_id: string; version_number: number; status: string; base_date: string;
  direct_cost_cents: number; category_subtotals_cents: Partial<Record<ResourceCategory, number>>;
  indirect_rate: string; indirect_cost_cents: number; other_indirect_cents: number; unit_price_cents: number;
  notes: string | null; change_reason: string | null;
  published_at: string | null; row_version: number; components: ApuComponent[];
}

export interface Apu {
  id: string; display_number: number; code: string; name: string; description: string | null; output_unit_id: string;
  scope: ApuScope; project_id: string | null; source_apu_id: string | null;
  classification: WorkClassification | null; status: string; archived_at: string | null; versions?: ApuVersion[];
}

export type ApuDetail = Apu & { versions: ApuVersion[] };

export interface ApuCopyRequest {
  source_apu_ids: string[];
  target_project_id: string;
}

export interface ApuExportRequest {
  apu_ids: string[];
}

export interface ApuListQuery {
  include_archived?: boolean;
  scope?: ApuScope;
  project_id?: string;
  classification?: WorkClassification;
  status?: string;
  q?: string;
}

export interface BudgetItem {
  id: string; section_id: string; code: string; description: string; quantity: string;
  unit_id: string; apu_version_id: string; unit_price_cents: number; subtotal_cents: number; sort_order: number;
}

export interface BudgetSection {
  id: string; budget_id: string; parent_id: string | null; code: string; name: string;
  classification: WorkClassification | null; sort_order: number; items: BudgetItem[];
}

export interface BudgetAdjustment {
  id: string; budget_id: string; name: string; kind: string; sort_order: number;
  cost_type: "indirect" | "tax"; rate: string | null; fixed_cents: number | null; base: string; amount_cents: number;
}

export interface Budget {
  id: string; display_number: number; project_id: string; code: string; name: string; revision_number: number;
  previous_budget_id: string | null; base_date: string; status: string; direct_total_cents: number;
  adjustment_total_cents: number; total_cents: number; published_at: string | null;
  row_version: number; archived_at: string | null; sections: BudgetSection[]; adjustments: BudgetAdjustment[];
}

export interface Canton {
  id: string; province_id: string; name: string;
}

export interface Parish {
  id: string; canton_id: string; name: string;
}

export interface AuditEvent {
  id: string; actor: string; entity_type: string; entity_id: string; action: string;
  before: Record<string, unknown> | null; after: Record<string, unknown> | null;
  reason: string | null; correlation_id: string; created_at: string;
}
