# APU Library, Classification, and Calculation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an ordered, reusable APU workflow that follows the reference Excel formulas, classifies APUs and budgets, generates internal codes, copies selected templates, links APUs to the imported budget, and exports selected models.

**Architecture:** Extend the existing modular FastAPI monolith with database-backed code counters, APU scope/classification metadata, explicit component input quantities, and complete version prices. Preserve published snapshots and expose selection/copy/export operations through focused endpoints. Extend the React/Vite workspace with typed filters, a KaTeX formula panel, selection-driven library actions, and classified budget editing.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Pydantic 2, pytest/Hypothesis, React 19, TypeScript 5.8, TanStack Query 5, Vite 7, Vitest, Testing Library, Playwright, KaTeX, Docker Compose.

## Global Constraints

- Money is stored only as integer USD cents in `BIGINT`; UI dollar input is converted with decimal `ROUND_HALF_UP`.
- Quantity, coefficient, waste, performance, and rates use fixed `NUMERIC(18,6)` and never `float` for official calculations.
- Published APU versions and published budgets remain immutable.
- Existing `XLS-*` codes and published totals remain traceable and unchanged during migration.
- A `kg` price is the price for exactly one kilogram; package conversion is not part of this delivery.
- Only APUs explicitly selected by the user are copied or exported.
- A copied APU is independent of its source and starts as a draft in the target project.
- Valid classifications are `preliminares`, `drenes_subdrenes`, `hidrosanitarias`, `cimentacion`, `estructura_metalica`, `mamposteria`, `acabados`, `electrico`, and `exteriores`.
- The imported reference budget retains its explicit 15% budget adjustment from `PRESUPUESTO!F104`.
- New backend behavior is developed with failing tests first; frontend behavior has component tests before implementation.

---

### Task 1: Classification catalog, automatic codes, and schema migration

**Files:**
- Create: `backend/app/core/catalogs.py`
- Create: `backend/app/core/codes.py`
- Create: `backend/migrations/versions/0002_apu_library_and_pricing.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/app/resources/schemas.py`
- Modify: `backend/app/resources/service.py`
- Test: `backend/tests/test_codes.py`
- Test: `backend/tests/test_schema.py`
- Test: `backend/tests/test_resources.py`

**Interfaces:**
- Produces: `WORK_CLASSIFICATIONS`, `classification_label(key)`, `next_code(session, namespace, prefix)`, optional `ResourceCreate.code`.
- Consumed by: APU creation, filtering, budget sections, UI catalog, and Excel import.

- [ ] **Step 1: Write failing catalog and code tests**

```python
def test_resource_code_is_generated_when_omitted(client, unit):
    first = client.post("/api/v1/resources", json={
        "name": "Arena", "category": "material", "unit_id": unit["id"]
    })
    second = client.post("/api/v1/resources", json={
        "name": "Grava", "category": "material", "unit_id": unit["id"]
    })
    assert first.status_code == second.status_code == 201
    assert first.json()["code"] == "MAT-0001"
    assert second.json()["code"] == "MAT-0002"

def test_classification_catalog_has_the_nine_official_sections():
    assert list(WORK_CLASSIFICATIONS) == [
        "preliminares", "drenes_subdrenes", "hidrosanitarias",
        "cimentacion", "estructura_metalica", "mamposteria",
        "acabados", "electrico", "exteriores",
    ]
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run: `cd backend && python -m pytest tests/test_codes.py tests/test_resources.py::test_resource_code_is_generated_when_omitted -v`  
Expected: FAIL because `catalogs`, `codes`, and optional codes do not exist.

- [ ] **Step 3: Add catalog, counter model, and transactional generator**

```python
WORK_CLASSIFICATIONS = {
    "preliminares": ("OBRAS PRELIMINARES", "PRE"),
    "drenes_subdrenes": ("DRENES Y SUBDRENES", "DRE"),
    "hidrosanitarias": ("OBRAS HIDROSANITARIAS", "HID"),
    "cimentacion": ("CIMENTACIÓN", "CIM"),
    "estructura_metalica": ("ESTRUCTURA METÁLICA", "MET"),
    "mamposteria": ("MAMPOSTERÍA", "MAM"),
    "acabados": ("ACABADOS", "ACA"),
    "electrico": ("SISTEMA ELÉCTRICO", "ELE"),
    "exteriores": ("EXTERIORES", "EXT"),
}

class CodeCounter(Base):
    __tablename__ = "code_counters"
    namespace: Mapped[str] = mapped_column(String(80), primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

def next_code(session: Session, namespace: str, prefix: str) -> str:
    counter = session.scalar(
        select(CodeCounter).where(CodeCounter.namespace == namespace).with_for_update()
    )
    if counter is None:
        counter = CodeCounter(namespace=namespace, next_value=2)
        session.add(counter)
        value = 1
    else:
        value = counter.next_value
        counter.next_value += 1
    session.flush()
    return f"{prefix}-{value:04d}"
```

`ResourceCreate.code` becomes `str | None`; `create_resource` uses category prefixes when it is absent and retains explicit/imported codes when supplied.

- [ ] **Step 4: Add migration columns and constraints**

The migration creates `code_counters`; adds `scope`, `project_id`, `source_apu_id`, and `classification` to `apus`; adds `indirect_rate`, `other_indirect_cents`, and `unit_price_cents` to `apu_versions`; adds `input_quantity` to `apu_components`; and adds `classification` to `budget_sections`. It backfills existing APUs as `general`, existing versions with `indirect_rate=0`, `other_indirect_cents=0`, and `unit_price_cents=direct_cost_cents`. Existing equipment/labor components with positive performance use `input_quantity=consumption_coefficient/performance`; material, transport, auxiliary, or missing-performance components use `input_quantity=consumption_coefficient`. The persisted coefficient and every published subtotal remain unchanged.

- [ ] **Step 5: Run schema and resource tests and verify GREEN**

Run: `cd backend && python -m pytest tests/test_codes.py tests/test_schema.py tests/test_resources.py -v`  
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/core/catalogs.py backend/app/core/codes.py backend/app/core/models.py backend/app/resources/schemas.py backend/app/resources/service.py backend/migrations/versions/0002_apu_library_and_pricing.py backend/tests/test_codes.py backend/tests/test_schema.py backend/tests/test_resources.py
git commit -m "feat: add classifications and automatic codes"
```

### Task 2: Excel-compatible APU calculation engine

**Files:**
- Modify: `backend/app/costs/calculator.py`
- Modify: `backend/app/apus/models.py`
- Modify: `backend/app/apus/schemas.py`
- Modify: `backend/app/apus/service.py`
- Test: `backend/tests/test_money.py`
- Test: `backend/tests/test_apus.py`

**Interfaces:**
- Consumes: resource categories, integer cents, fixed-decimal inputs.
- Produces: `effective_coefficient(category, quantity, performance)`, `component_total(...)`, and `recalculate_version(version)` with full APU price.

- [ ] **Step 1: Write failing formula tests**

```python
@pytest.mark.parametrize(("category", "quantity", "performance", "price", "expected"), [
    ("equipment", Decimal("2.000000"), Decimal("0.500000"), 333, 333),
    ("labor", Decimal("0.500000"), Decimal("0.015000"), 439, 3),
    ("material", Decimal("2.500000"), None, 101, 253),
    ("transport", Decimal("1.250000"), None, 400, 500),
])
def test_excel_component_formulas(category, quantity, performance, price, expected):
    coefficient = effective_coefficient(category, quantity, performance)
    assert component_total(price, coefficient, Decimal("0.000000")) == expected

def test_apu_price_adds_indirects_and_other_indirects(client):
    version = create_draft_with_component(client, amount_cents=1000, quantity="2.000000")
    updated = client.patch(version_url(version), json={
        "indirect_rate": "0.150000", "other_indirect_cents": 25,
        "row_version": version["row_version"],
    }).json()
    assert updated["direct_cost_cents"] == 2000
    assert updated["indirect_cost_cents"] == 300
    assert updated["unit_price_cents"] == 2325
```

- [ ] **Step 2: Run focused tests and verify RED**

Run: `cd backend && python -m pytest tests/test_money.py tests/test_apus.py -k "excel_component or apu_price_adds" -v`  
Expected: FAIL because explicit quantity and complete APU pricing are absent.

- [ ] **Step 3: Implement fixed-decimal formulas**

```python
def effective_coefficient(
    category: str,
    quantity: Decimal,
    performance: Decimal | None,
) -> Decimal:
    require_non_negative(cantidad=quantity)
    if category in {"equipment", "labor"}:
        if performance is None or performance <= 0:
            raise ValueError("Equipo y mano de obra requieren rendimiento positivo.")
        return (quantity * performance).quantize(Decimal("0.000001"))
    return quantity

def recalculate_version(version: ApuVersion) -> int:
    version.direct_cost_cents = sum(recalculate_component(c) for c in version.components)
    version.indirect_cost_cents = percentage_total(
        version.direct_cost_cents, version.indirect_rate
    )
    version.unit_price_cents = (
        version.direct_cost_cents
        + version.indirect_cost_cents
        + version.other_indirect_cents
    )
    return version.unit_price_cents
```

Schemas expose `input_quantity`, `consumption_coefficient`, category subtotals, `indirect_rate`, `indirect_cost_cents`, `other_indirect_cents`, and `unit_price_cents`. New equipment/labor components require performance; material/transport ignore performance in the official coefficient.

- [ ] **Step 4: Preserve published snapshots and duplication values**

Update publish and duplicate paths to copy the complete price fields and `input_quantity`. Published versions cannot be recalculated or edited. Existing API payloads that provide only `consumption_coefficient` remain accepted for migration/import compatibility; new UI payloads provide `input_quantity`.

- [ ] **Step 5: Run all cost and APU tests and verify GREEN**

Run: `cd backend && python -m pytest tests/test_money.py tests/test_apus.py -v`  
Expected: PASS, including previous snapshot tests.

- [ ] **Step 6: Commit**

```bash
git add backend/app/costs/calculator.py backend/app/apus/models.py backend/app/apus/schemas.py backend/app/apus/service.py backend/tests/test_money.py backend/tests/test_apus.py
git commit -m "feat: calculate complete APU unit prices"
```

### Task 3: General library, project APUs, filters, and selective copy

**Files:**
- Modify: `backend/app/apus/schemas.py`
- Modify: `backend/app/apus/repository.py`
- Modify: `backend/app/apus/service.py`
- Modify: `backend/app/apus/router.py`
- Test: `backend/tests/test_apu_library.py`

**Interfaces:**
- Produces: `GET /api/v1/apus?scope=&project_id=&classification=&status=&q=`, `POST /api/v1/apus/copy-to-project`, `ApuCopyRequest(source_apu_ids, target_project_id)`.
- Consumed by: APU library UI and budget APU selector.

- [ ] **Step 1: Write failing selection and isolation tests**

```python
def test_copy_only_selected_published_apus(client, project):
    first = create_published_apu(client, classification="preliminares")
    second = create_published_apu(client, classification="acabados")
    response = client.post("/api/v1/apus/copy-to-project", json={
        "source_apu_ids": [first["apu_id"]],
        "target_project_id": project["id"],
    })
    assert response.status_code == 201
    copies = response.json()
    assert len(copies) == 1
    assert copies[0]["source_apu_id"] == first["apu_id"]
    assert copies[0]["name"] != second["name"]
    assert copies[0]["scope"] == "project"
    assert copies[0]["project_id"] == project["id"]
    assert copies[0]["versions"][0]["status"] == "draft"

def test_copy_is_independent_from_source(client, project):
    source = create_published_apu(client)
    copy = copy_apu(client, source, project)
    duplicate_and_change_source(client, source)
    assert client.get(f"/api/v1/apus/{copy['id']}").json()["versions"][0]["unit_price_cents"] == copy["versions"][0]["unit_price_cents"]
```

- [ ] **Step 2: Run and verify RED**

Run: `cd backend && python -m pytest tests/test_apu_library.py -v`  
Expected: FAIL with missing endpoint and fields.

- [ ] **Step 3: Implement filtered repository query**

```python
def list_apus(session, *, scope=None, project_id=None, classification=None, status=None, query=None):
    statement = select(Apu).where(Apu.archived_at.is_(None))
    if scope: statement = statement.where(Apu.scope == scope)
    if project_id: statement = statement.where(Apu.project_id == project_id)
    if classification: statement = statement.where(Apu.classification == classification)
    if status: statement = statement.where(Apu.status == status)
    if query: statement = statement.where(Apu.name.ilike(f"%{query.strip()}%"))
    return list(session.scalars(statement.order_by(Apu.classification, Apu.name)).all())
```

- [ ] **Step 4: Implement atomic selective copy**

`copy_to_project` validates the project and every source before creating anything, selects each latest published version, allocates a new classification-prefixed code, clones components and frozen prices into version 1 draft, records `source_apu_id`, and writes one correlation ID across copy audit events.

- [ ] **Step 5: Run tests and verify GREEN**

Run: `cd backend && python -m pytest tests/test_apu_library.py tests/test_apus.py -v`  
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/apus/schemas.py backend/app/apus/repository.py backend/app/apus/service.py backend/app/apus/router.py backend/tests/test_apu_library.py
git commit -m "feat: add selective APU library copies"
```

### Task 4: Classified budgets and complete APU price linkage

**Files:**
- Modify: `backend/app/budgets/models.py`
- Modify: `backend/app/budgets/schemas.py`
- Modify: `backend/app/budgets/service.py`
- Modify: `backend/app/budgets/repository.py`
- Test: `backend/tests/test_budgets.py`

**Interfaces:**
- Consumes: published `ApuVersion.unit_price_cents`, official classifications.
- Produces: classified sections and budget items frozen at the complete APU price.

- [ ] **Step 1: Write failing budget tests**

```python
def test_section_requires_official_classification(client, draft_budget):
    invalid = client.post(section_url(draft_budget), json={
        "classification": "obra_gris", "row_version": draft_budget["row_version"]
    })
    assert invalid.status_code == 422

def test_budget_item_freezes_complete_apu_price(client):
    published = create_published_apu(client, direct=1000, indirect_rate="0.150000")
    budget = add_published_apu_to_budget(client, published, quantity="2.000000")
    item = budget["sections"][0]["items"][0]
    assert item["unit_price_cents"] == 1150
    assert item["subtotal_cents"] == 2300
```

- [ ] **Step 2: Run and verify RED**

Run: `cd backend && python -m pytest tests/test_budgets.py -k "classification or complete_apu_price" -v`  
Expected: FAIL because sections are free-form and items use direct cost.

- [ ] **Step 3: Implement classification and complete price snapshot**

`SectionCreate` requires the catalog key and derives canonical code/name/sort order unless an imported explicit code is supplied. `add_item` reads only a published version and stores `apu_version.unit_price_cents`; item totals continue through `item_total` and line-level `ROUND_HALF_UP`.

- [ ] **Step 4: Verify summary grouping and immutability**

Extend summary tests so section totals follow the nine-order catalog and published budget items do not change after source APU edits.

- [ ] **Step 5: Run all budget tests and verify GREEN**

Run: `cd backend && python -m pytest tests/test_budgets.py -v`  
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/budgets/models.py backend/app/budgets/schemas.py backend/app/budgets/service.py backend/app/budgets/repository.py backend/tests/test_budgets.py
git commit -m "feat: link classified budgets to complete APU prices"
```

### Task 5: Selected APU and classified budget Excel exports

**Files:**
- Create: `backend/app/apus/export.py`
- Modify: `backend/app/apus/router.py`
- Modify: `backend/app/budgets/export.py`
- Test: `backend/tests/test_apu_export.py`
- Test: `backend/tests/test_export.py`

**Interfaces:**
- Produces: `POST /api/v1/apus/export.xlsx` accepting `{apu_ids: UUID[]}` and enhanced budget workbook columns.
- Consumed by: APU selection UI.

- [ ] **Step 1: Write failing workbook tests**

```python
def test_selected_apu_export_contains_only_requested_models(client):
    first = create_published_apu(client, classification="preliminares")
    second = create_published_apu(client, classification="acabados")
    response = client.post("/api/v1/apus/export.xlsx", json={"apu_ids": [first["apu_id"]]})
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    assert workbook.sheetnames == ["Índice", "APUs", "Recursos", "Trazabilidad"]
    names = [cell.value for cell in workbook["Índice"]["B"]]
    assert first["name"] in names
    assert second["name"] not in names
    assert workbook["APUs"]["L3"].value == first["unit_price_cents"] / 100
```

- [ ] **Step 2: Run and verify RED**

Run: `cd backend && python -m pytest tests/test_apu_export.py tests/test_export.py -v`  
Expected: FAIL because selected export and enhanced columns do not exist.

- [ ] **Step 3: Build auditable exports**

The APU workbook includes selected IDs only, frozen component price data, classification, scope/source, indirect breakdown, fixed-decimal quantities, formula descriptions, freeze panes, filters, explicit number formats, and no live external references. The budget workbook includes classification and complete unit price while retaining its existing five-sheet contract.

- [ ] **Step 4: Add export audit events and deterministic filenames**

Use filename `APUS_SELECCIONADOS_<yyyy-mm-dd>.xlsx`; record SHA-256, selected IDs, filename, and actor in audit. Preserve existing budget export audit behavior.

- [ ] **Step 5: Run export tests and verify GREEN**

Run: `cd backend && python -m pytest tests/test_apu_export.py tests/test_export.py -v`  
Expected: PASS with no formula/reference errors.

- [ ] **Step 6: Commit**

```bash
git add backend/app/apus/export.py backend/app/apus/router.py backend/app/budgets/export.py backend/tests/test_apu_export.py backend/tests/test_export.py
git commit -m "feat: export selected APUs and classified budgets"
```

### Task 6: Typed frontend foundation and KaTeX formula component

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/shared/api.ts`
- Create: `frontend/src/shared/catalogs.ts`
- Create: `frontend/src/shared/components/Formula.tsx`
- Test: `frontend/tests/formula.test.tsx`

**Interfaces:**
- Produces: typed classification catalog, extended APU types, `copyApusToProject`, `exportSelectedApus`, and accessible `<Formula expression label />`.
- Consumed by: resource, APU, and budget screens.

- [ ] **Step 1: Install KaTeX through the project package manager**

Run: `cd frontend && npm install katex@^0.16.22 && npm install -D @types/katex@^0.16.7`  
Expected: package and lockfile contain pinned compatible ranges.

- [ ] **Step 2: Write failing formula component test**

```tsx
it("renders the APU equation with an accessible text alternative", () => {
  render(<Formula expression="C_D=C_E+C_{MO}+C_M+C_T" label="Suma del costo directo" />);
  expect(screen.getByLabelText("Suma del costo directo")).toBeInTheDocument();
  expect(document.querySelector(".katex")).toBeInTheDocument();
});
```

- [ ] **Step 3: Run and verify RED**

Run: `cd frontend && npm test -- --run tests/formula.test.tsx`  
Expected: FAIL because `Formula` does not exist.

- [ ] **Step 4: Implement the formula and API types**

```tsx
import katex from "katex";
import "katex/dist/katex.min.css";

export function Formula({ expression, label }: { expression: string; label: string }) {
  return (
    <span
      className="formula"
      aria-label={label}
      dangerouslySetInnerHTML={{ __html: katex.renderToString(expression, { throwOnError: false }) }}
    />
  );
}
```

Add exact unions for `WorkClassification`, `ApuScope`, resource categories, new price fields, input quantities, copy request/response, and filtered query parameters. Independent requests are issued with `Promise.all` in page loaders.

- [ ] **Step 5: Run test, typecheck, and build**

Run: `cd frontend && npm test -- --run tests/formula.test.tsx && npm run build`  
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/shared/types.ts frontend/src/shared/api.ts frontend/src/shared/catalogs.ts frontend/src/shared/components/Formula.tsx frontend/tests/formula.test.tsx
git commit -m "feat: add typed APU catalogs and formulas"
```

### Task 7: Resource and price organization UX

**Files:**
- Modify: `frontend/src/modules/resources/ResourcesPage.tsx`
- Modify: `frontend/src/modules/resources/PricesPanel.tsx`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/resources.test.tsx`

**Interfaces:**
- Consumes: optional resource code API and unit catalog.
- Produces: category-filtered resource list and direct unit-aware price input.

- [ ] **Step 1: Write failing user-flow tests**

```tsx
it("creates a kilogram resource without requesting a code", async () => {
  render(<ResourcesPage />);
  await user.click(screen.getByRole("button", { name: /nuevo recurso/i }));
  expect(screen.queryByLabelText(/^código$/i)).not.toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText(/unidad/i), kgUnitId);
  expect(screen.getByText("El precio corresponde a 1 kg.")).toBeInTheDocument();
});

it("filters resources by price category", async () => {
  render(<ResourcesPage />);
  await user.click(screen.getByRole("button", { name: /materiales/i }));
  expect(screen.getByText("Cemento")).toBeInTheDocument();
  expect(screen.queryByText("Albañil")).not.toBeInTheDocument();
});
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run tests/resources.test.tsx`  
Expected: FAIL because code is mandatory and category/unit guidance is absent.

- [ ] **Step 3: Implement the forms and filters**

Remove code input from create form; show generated code as secondary metadata after creation. Add category tabs with counts, unit-aware helper copy, a dollar input that previews exact stored cents, and grouped price history. Preserve provider/date/location fields and keyboard focus.

- [ ] **Step 4: Run tests and build**

Run: `cd frontend && npm test -- --run tests/resources.test.tsx && npm run build`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/resources/ResourcesPage.tsx frontend/src/modules/resources/PricesPanel.tsx frontend/src/styles/global.css frontend/tests/resources.test.tsx
git commit -m "feat: organize resource prices by category"
```

### Task 8: APU library, selection, copy, pricing, and formula UX

**Files:**
- Modify: `frontend/src/modules/apus/ApusPage.tsx`
- Modify: `frontend/src/modules/apus/ApuEditor.tsx`
- Modify: `frontend/src/modules/apus/ApuComponentsTable.tsx`
- Create: `frontend/src/modules/apus/ApuLibraryToolbar.tsx`
- Create: `frontend/src/modules/apus/ApuCostBreakdown.tsx`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/apu-editor.test.tsx`
- Test: `frontend/tests/apu-library.test.tsx`

**Interfaces:**
- Consumes: filtered APU API, selective copy/export API, formula component, projects/resources/prices.
- Produces: full reusable APU workspace.

- [ ] **Step 1: Write failing library and calculation tests**

```tsx
it("copies only checked APUs into the chosen project", async () => {
  render(<ApusPage />);
  await user.click(screen.getByRole("checkbox", { name: /replanteo/i }));
  await user.selectOptions(screen.getByLabelText(/proyecto destino/i), projectId);
  await user.click(screen.getByRole("button", { name: /copiar 1 apu/i }));
  expect(copyApusToProject).toHaveBeenCalledWith({
    source_apu_ids: [replanteoId], target_project_id: projectId,
  });
});

it("shows Excel category totals and complete APU price", async () => {
  render(<ApuEditor apu={apuWithBreakdown} />);
  expect(screen.getByText("Equipo")).toHaveTextContent("$1.25");
  expect(screen.getByText("Costo directo")).toHaveTextContent("$10.00");
  expect(screen.getByText("Indirectos 15%")).toHaveTextContent("$1.50");
  expect(screen.getByText("Precio unitario del APU")).toHaveTextContent("$11.50");
});
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run tests/apu-editor.test.tsx tests/apu-library.test.tsx`  
Expected: FAIL because scope filters, checkboxes, copy toolbar, and price breakdown are absent.

- [ ] **Step 3: Implement library navigation and selection**

Add General/Project/Other project contexts, classification/status/search filters, checked-row selection, destination selector, copy button with count, and selected export. Selection state uses `Set<string>` and is cleared only after successful mutation.

- [ ] **Step 4: Implement Excel-shaped editor**

Group components into Equipment, Labor, Materials, and Transport. For equipment/labor show Quantity, Tariff, Cost/hour, Performance, Total; for material/transport show Unit, Quantity, Price, Total. Add indirect rate and other-indirect inputs for drafts, category subtotal cards, complete price, and KaTeX formulas with accessible labels.

- [ ] **Step 5: Run tests, lint, and build**

Run: `cd frontend && npm test -- --run tests/apu-editor.test.tsx tests/apu-library.test.tsx && npm run lint && npm run build`  
Expected: PASS with no warnings.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/modules/apus frontend/src/styles/global.css frontend/tests/apu-editor.test.tsx frontend/tests/apu-library.test.tsx
git commit -m "feat: build reusable classified APU workspace"
```

### Task 9: Classified budget selection and traceability UX

**Files:**
- Modify: `frontend/src/modules/budgets/BudgetsPage.tsx`
- Modify: `frontend/src/modules/budgets/BudgetEditor.tsx`
- Modify: `frontend/src/modules/budgets/CostSummary.tsx`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/budget-editor.test.tsx`

**Interfaces:**
- Consumes: official classifications and project published APUs.
- Produces: classified sections, complete-price item creation, and source APU traceability.

- [ ] **Step 1: Write failing budget UI tests**

```tsx
it("creates an official section and fills an item from a published APU", async () => {
  render(<BudgetEditor budget={draftBudget} />);
  await user.selectOptions(screen.getByLabelText(/clasificación/i), "cimentacion");
  await user.click(screen.getByRole("button", { name: /agregar capítulo/i }));
  await user.selectOptions(screen.getByLabelText(/apu publicado/i), publishedApuVersionId);
  expect(screen.getByLabelText(/unidad/i)).toHaveValue("m3");
  expect(screen.getByText(/precio unitario.*11\.50/i)).toBeInTheDocument();
});
```

- [ ] **Step 2: Run and verify RED**

Run: `cd frontend && npm test -- --run tests/budget-editor.test.tsx`  
Expected: FAIL because section and item inputs are free-form.

- [ ] **Step 3: Implement classified budget workflow**

Replace free-form section name/code inputs with the official catalog selector. Limit the APU selector to published versions valid for the project context, fill unit/description/price preview from selection, keep quantity editable to six decimals, and link each row to the source APU detail.

- [ ] **Step 4: Run tests and build**

Run: `cd frontend && npm test -- --run tests/budget-editor.test.tsx && npm run build`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/budgets frontend/src/styles/global.css frontend/tests/budget-editor.test.tsx
git commit -m "feat: organize budgets by construction classification"
```

### Task 10: Reusable reference Excel import and database backfill

**Files:**
- Create: `backend/app/imports/__init__.py`
- Create: `backend/app/imports/reference_budget.py`
- Create: `backend/tests/fixtures/reference_budget_expected.json`
- Create: `backend/tests/test_reference_import.py`
- Modify: `backend/app/core/seed.py`
- Modify: `README.md`

**Interfaces:**
- Produces: `import_reference_budget(session, workbook_path, project_id, correlation_id)` and idempotent CLI/module entry.
- Consumes: the reference workbook, classification catalog, imported `XLS-*` APUs/resources, budget/APU services.

- [ ] **Step 1: Write failing parser and reconciliation tests**

```python
def test_reference_budget_parser_finds_official_structure(reference_workbook):
    parsed = parse_reference_budget(reference_workbook)
    assert [section.classification for section in parsed.sections] == list(WORK_CLASSIFICATIONS)
    assert sum(len(section.items) for section in parsed.sections) == 85
    assert parsed.adjustment.rate == Decimal("0.150000")

def test_reference_import_is_idempotent_and_links_every_item(db_session, reference_workbook, project):
    first = import_reference_budget(db_session, reference_workbook, project.id, uuid4())
    second = import_reference_budget(db_session, reference_workbook, project.id, uuid4())
    assert first.id == second.id
    assert all(item.apu_version_id for section in first.sections for item in section.items)
    assert first.total_cents == EXPECTED_REFERENCE_TOTAL_CENTS
```

- [ ] **Step 2: Run and verify RED**

Run: `cd backend && python -m pytest tests/test_reference_import.py -v`  
Expected: FAIL because importer is absent.

- [ ] **Step 3: Implement formula-aware parsing**

Read `PRESUPUESTO` values and formulas with `openpyxl(data_only=False)` plus cached values from `data_only=True`. Identify section rows by the nine canonical labels, item rows by numeric item cells, APU references from `E` formulas, line totals with decimal `ROUND_HALF_UP`, and the `F104` 15% adjustment. Reject formula errors as values and return a structured diagnostics list.

- [ ] **Step 4: Implement complete linking**

Map valid APU references to the imported `XLS-APU-*` source row metadata. For items without detailed APUs, create a clearly named general APU with one auxiliary resource at the offered price and coefficient one, publish it, and mark its description as a price-only reference. Create nine classified sections, 85 linked items, and the explicit 15% budget adjustment. The import key uses workbook filename, source date, and project ID so reruns return the existing budget.

- [ ] **Step 5: Reconcile source totals**

Store expected section/item/adjustment totals in `reference_budget_expected.json`; tests assert every line and section, not only the grand total. Any difference greater than one cent fails the import and includes the source cell address.

- [ ] **Step 6: Run importer tests and all backend tests**

Run: `cd backend && python -m pytest tests/test_reference_import.py -v && python -m pytest -v`  
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/imports backend/tests/fixtures/reference_budget_expected.json backend/tests/test_reference_import.py backend/app/core/seed.py README.md
git commit -m "feat: link reference Excel APUs to its budget"
```

### Task 11: End-to-end verification, visual QA, and Docker data migration

**Files:**
- Modify: `frontend/e2e/cost-flow.spec.ts`
- Modify: `README.md`
- Modify only if verification finds defects: files owned by Tasks 1–10

**Interfaces:**
- Consumes: all completed backend/frontend contracts.
- Produces: verified running demo and migrated reference data.

- [ ] **Step 1: Add the failing E2E scenario before the final integration**

```ts
test("selects a general APU, copies it, publishes it, and adds it to a classified budget", async ({ page }) => {
  await page.goto("/apus");
  await page.getByRole("tab", { name: "Biblioteca general" }).click();
  await page.getByRole("checkbox", { name: /replanteo y nivelacion/i }).check();
  await page.getByLabel("Proyecto destino").selectOption({ label: "Casa Bellavista" });
  await page.getByRole("button", { name: "Copiar 1 APU" }).click();
  await expect(page.getByText("1 APU copiado al proyecto")).toBeVisible();
  await expect(page.getByText("Precio unitario del APU")).toBeVisible();
});
```

- [ ] **Step 2: Run complete automated verification**

Run:

```powershell
cd backend
python -m pytest -v --cov=app
cd ..\frontend
npm test -- --run
npm run lint
npm run build
npm run e2e
```

Expected: all commands exit 0 with no failed tests.

- [ ] **Step 3: Rebuild and migrate Docker**

Run: `docker compose up -d --build`  
Expected: Alembic upgrades to `0002`; backend, db, and frontend report healthy.

- [ ] **Step 4: Execute the reference import against PostgreSQL**

Run the documented idempotent import command using `C:\Users\josti\Downloads\PRESUPUESTO (1) - completo (1).xlsx`; run it twice and confirm the second run creates zero additional resources, APUs, sections, items, prices, or budgets.

- [ ] **Step 5: Verify authoritative API counts and invariants**

Verify all imported resources have integer-cent prices, every imported APU has a classification and complete integer-cent price, copied APUs have source/project links, all 85 budget rows have published APU versions, the nine section totals reconcile, and all numeric JSON fields use integer cents or six-decimal strings.

- [ ] **Step 6: Perform browser visual QA**

At desktop and mobile widths inspect `/resources`, `/apus`, and `/budgets`. Confirm no clipped tables, formula overflow, inaccessible controls, hidden focus, broken empty states, or horizontal page overflow. Correct material defects and rerun the affected tests.

- [ ] **Step 7: Verify exported workbooks**

Download one selected-APU workbook and the imported budget workbook; inspect formulas/values, scan for `#REF!`, `#VALUE!`, `#DIV/0!`, `#NAME?`, and `#N/A`, and render every sheet for a visual pass.

- [ ] **Step 8: Commit final integration**

```bash
git add frontend/e2e/cost-flow.spec.ts README.md
git commit -m "test: verify reusable APU cost workflow"
```
