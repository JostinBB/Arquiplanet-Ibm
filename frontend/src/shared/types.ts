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
  client_id?: string | null; client?: ClientSummary | null; responsible_name?: string | null;
  project_type_id?: string | null; project_type?: ProjectType | null; approx_area?: string | null;
  floor_count?: number | null; tentative_start_date?: string | null; needs_profile_completion?: boolean;
}

export interface ClientSummary {
  id: string; display_number: number; name: string; client_type: "person" | "company";
}

export interface Client extends ClientSummary {
  identification: string | null; email: string | null; phone: string | null;
  address: string | null; notes: string | null; archived_at: string | null;
}

export interface ClientCreate {
  name: string; client_type: "person" | "company"; identification?: string | null;
  email?: string | null; phone?: string | null; address?: string | null; notes?: string | null;
}

export interface ProjectType {
  id: string; key: string; name: string; sort_order: number;
}

export interface ProjectTemplateSection {
  id: string; work_classification_id: string; classification_key: WorkClassification;
  name: string; sort_order: number;
}

export interface ProjectTemplate {
  id: string; key: string; name: string; description: string; project_type_id: string;
  is_system: boolean; sections: ProjectTemplateSection[];
}

export interface LocationSearchResult {
  id: string; official_code: string; name: string; parish_type: string; canton_id: string;
  canton: string; province: string; country: string; label: string; is_active: boolean;
}

export interface ProjectOnboardingResult {
  project: Project; default_calendar_id: string; initial_budget_id: string | null;
  applied_template_id: string | null;
}

export interface ProjectDashboardActivity {
  id: string; name: string; planned_start: string | null; planned_finish: string | null;
  forecast_start: string | null; forecast_finish: string | null; is_critical: boolean; status: string;
}

export interface ProjectDashboardAlert {
  code: string; severity: string; title: string; message: string;
}

export interface ProjectDashboardRead {
  project_id: string; as_of: string; budget_total_cents: number | null;
  physical_progress_percent: string | null; economic_progress_percent: string | null;
  planned_start: string | null; forecast_finish: string | null; delay_days: number | null;
  upcoming_activities: ProjectDashboardActivity[]; alerts: ProjectDashboardAlert[];
  warning_codes: string[];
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

export type ScheduleDependencyType = "FS" | "SS" | "FF" | "SF";
export interface WorkCalendarWeekday { weekday: number; is_working: boolean; }
export interface WorkCalendarException { id: string; exception_date: string; is_working: boolean; description: string; }
export interface WorkCalendar {
  id: string; project_id: string; name: string; hours_per_day: string; timezone: string;
  is_default: boolean; row_version: number; archived_at: string | null;
  weekdays: WorkCalendarWeekday[]; exceptions: WorkCalendarException[];
}
export interface ScheduleActivity {
  id: string; schedule_id: string; parent_id: string | null; work_calendar_id?: string | null; name: string; activity_type: string;
  planned_start: string | null; planned_finish: string | null; duration_days: number | null;
  planned_quantity: string | null; daily_productivity: string | null; crews: number; duration_source: string;
  early_start: string | null; early_finish: string | null; late_start: string | null; late_finish: string | null;
  total_float_days: number | null; is_critical: boolean; status: string; sort_order: number; row_version: number;
}
export interface ScheduleDependency { id: string; predecessor_id: string; successor_id: string; dependency_type: ScheduleDependencyType; lag_days: number; }
export interface ScheduleBaseline { id: string; schedule_id: string; number: number; name: string; reason: string; created_at: string; activities: Array<{ activity_id: string; activity_name: string; planned_start: string | null; planned_finish: string | null; duration_days: number | null; planned_quantity: string | null }>; }
export interface ScheduleProgress { id: string; activity_id: string; entry_date: string; cumulative_quantity: string; cumulative_percent: string; observation: string | null; supersedes_entry_id: string | null; created_at: string; }
export interface ScheduleConstraint { id: string; activity_id: string; constraint_type: string; description: string; responsible: string; required_by: string; status: "open" | "released"; released_on: string | null; }
export interface ScheduleCommitment { id: string; weekly_plan_id: string; activity_id: string; committed_quantity: string | null; status: "planned" | "completed" | "not_completed" | "withdrawn"; failure_reason: string | null; notes: string | null; }
export interface ScheduleWeeklyPlan { id: string; schedule_id: string; week_start: string; window_end: string; status: "draft" | "locked"; notes: string | null; locked_at: string | null; commitments: ScheduleCommitment[]; }
export interface SchedulePpc { weekly_plan_id: string; week_start: string; completed: number; not_completed: number; ppc_percent: string | null; }
export interface Schedule { id: string; budget_id: string; project_id: string; work_calendar_id: string; name: string; start_date: string; status: string; row_version: number; archived_at: string | null; activities: ScheduleActivity[]; activity_budget_items: Array<{ activity_id: string; budget_item_id: string; allocated_quantity: string }>; dependencies: ScheduleDependency[]; baselines: ScheduleBaseline[]; progress_entries: ScheduleProgress[]; constraints: ScheduleConstraint[]; weekly_plans: ScheduleWeeklyPlan[]; }

export type DailyEntryStatus = "worked" | "started" | "completed" | "suspended" | "not_worked";
export type ExecutionCostCategory = "labor" | "equipment" | "transport" | "subcontract" | "extra";
export interface DailyActivityEntry {
  id: string; daily_report_id: string; activity_id: string; entry_status: DailyEntryStatus;
  quantity_today: string; work_hours: string; crew_size: number; remaining_duration_days: number | null;
  notes: string | null; created_at: string;
}
export interface ExecutionCostEntry {
  id: string; daily_report_id: string; activity_id: string; budget_item_id: string;
  category: ExecutionCostCategory; description: string; quantity: string; unit_cost_cents: number;
  total_cents: number; reference: string | null; created_at: string;
}
export interface DailyReport {
  id: string; project_id: string; schedule_id: string; report_date: string; responsible: string;
  weather: "despejado" | "nublado" | "lluvia" | "tormenta" | "otro"; working_hours: string;
  general_notes: string | null; non_working_reason: string | null; status: "draft" | "published" | "corrected";
  corrects_report_id: string | null; correction_reason: string | null; published_at: string | null;
  row_version: number; created_at: string; updated_at: string; activities: DailyActivityEntry[]; costs: ExecutionCostEntry[];
}
export interface ActivityActualState {
  activity_id: string; actual_start: string | null; actual_finish: string | null; cumulative_quantity: string;
  remaining_duration_days: number | null; observed_productivity: string | null;
  status: "not_started" | "in_progress" | "suspended" | "completed";
}
export interface ForecastActivity {
  activity_id: string; actual_start: string | null; actual_finish: string | null; forecast_start: string | null;
  forecast_finish: string | null; remaining_duration_days: number; calendar_source: "schedule" | "activity";
  warning_codes: string[];
}
export interface ScheduleForecast {
  schedule_id: string; status_date: string; projected_finish: string | null;
  activities: ForecastActivity[]; warning_codes: string[];
}
export interface AnalyticsWarning { code: string; message: string; }
export interface EarnedValue {
  bac_cents: number; pv_cents: number; ev_cents: number; ac_cents: number; sv_cents: number; cv_cents: number;
  spi: string | null; cpi: string | null; etc_cents: number | null; eac_cents: number | null;
}
export interface AnalyticsAlert {
  code: string; severity: "critical" | "warning" | "info"; title: string; message: string;
  activity_id: string | null; report_id: string | null;
}
export interface AnalyticsOverview {
  project_id: string; schedule_id: string; baseline_id: string | null; status_date: string; formula_version: string;
  calculated_at: string; warnings: AnalyticsWarning[]; earned_value: EarnedValue;
  forecast: { projected_finish: string | null; warning_codes: string[] };
  physical_percent: string; ppc_percent: string | null; alerts: AnalyticsAlert[];
}
export interface CurvePoint { on_date: string; pv_cents: number; ev_cents: number; ac_cents: number; }
export interface AnalyticsCurve {
  project_id: string; schedule_id: string; baseline_id: string | null; status_date: string; formula_version: string;
  bucket: "day" | "week"; warnings: AnalyticsWarning[]; points: CurvePoint[];
}
export interface ActivityComparison {
  activity_id: string; activity_name: string; baseline_start: string | null; baseline_finish: string | null;
  forecast_start: string | null; forecast_finish: string | null; actual_start: string | null; actual_finish: string | null;
  warning_codes: string[];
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

export type DocumentPreviewKind = "pdf" | "image" | "text";

export interface DocumentCategory {
  id: string;
  key: string;
  name: string;
  description: string;
  sort_order: number;
  folder_count: number;
  document_count: number;
}

export interface ProjectFolder {
  id: string;
  project_id: string;
  category_id: string;
  parent_id: string | null;
  name: string;
  deleted_at: string | null;
  purge_after: string | null;
  row_version: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentTag {
  id: string;
  name: string;
}

export interface DocumentRevision {
  id: string;
  revision_number: number;
  original_filename: string;
  safe_extension: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  note: string | null;
  uploaded_by: string;
  created_at: string;
  preview_kind: DocumentPreviewKind | null;
}

export interface ProjectDocument {
  id: string;
  project_id: string;
  category_id: string;
  folder_id: string | null;
  title: string;
  description: string | null;
  deleted_at: string | null;
  purge_after: string | null;
  row_version: number;
  created_at: string;
  updated_at: string;
  category: DocumentCategory;
  current_revision: DocumentRevision;
  revision_count: number;
  tags: DocumentTag[];
}

export interface DocumentItem {
  kind: "folder" | "document";
  folder: ProjectFolder | null;
  document: ProjectDocument | null;
}

export interface ProjectStorageSummary {
  used_bytes: number;
  document_count: number;
  deleted_count: number;
}

export interface DocumentItemPage {
  items: DocumentItem[];
  total: number;
  limit: number;
  offset: number;
  storage: ProjectStorageSummary;
}

export interface DocumentUploadResult {
  document: ProjectDocument;
  revision: DocumentRevision;
  is_new_document: boolean;
  created_revision: boolean;
  storage: ProjectStorageSummary;
}

export interface UploadProgress {
  loaded: number;
  total: number | null;
  percent: number | null;
}

export interface DocumentArchiveSelection {
  document_ids: string[];
  folder_ids: string[];
  include_history: boolean;
}

export interface DocumentBulkSelection {
  document_ids: string[];
  folder_ids: string[];
  row_versions: Record<string, number>;
}

export interface DocumentBulkMove extends DocumentBulkSelection {
  category_id: string;
  folder_id?: string | null;
}

export interface DocumentMutationResult {
  document_count: number;
  folder_count: number;
}

export interface DocumentTrashItem {
  kind: "folder" | "document";
  folder: ProjectFolder | null;
  document: ProjectDocument | null;
}

export interface DocumentTrashPage {
  items: DocumentTrashItem[];
  total: number;
  limit: number;
  offset: number;
}
