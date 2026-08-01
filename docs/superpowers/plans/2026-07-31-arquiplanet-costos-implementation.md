# Arquiplanet Costos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir la primera demo completa de Arquiplanet Costos para proyectos, recursos, precios, APUs versionados, presupuestos auditables y exportación Excel.

**Architecture:** Monolito modular con una API FastAPI síncrona sobre PostgreSQL y una SPA React/Vite. Los módulos de dominio se comunican por servicios explícitos; el backend calcula y persiste todos los importes oficiales y el frontend funciona como mesa técnica de captura y consulta.

**Tech Stack:** Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, PostgreSQL 16, openpyxl, pytest, Hypothesis, React 19, TypeScript, Vite, React Router, TanStack Query/Table, React Hook Form, Zod, Vitest, Testing Library, Playwright y Docker Compose.

## Global Constraints

- La raíz es `C:\Users\josti\OneDrive\Desktop\Proyectos-jostinbb\Arquiplanet\Arquiplanet-IMB`.
- Todo importe monetario oficial es un entero `BIGINT` en centavos USD; no se usa `float`.
- Cantidades, coeficientes, desperdicios, rendimientos y tasas usan `NUMERIC(18,6)` y viajan por JSON como cadenas.
- El redondeo persistido es `ROUND_HALF_UP` al centavo, primero por línea y después por suma.
- FastAPI es la única autoridad de cálculo; React nunca envía totales confiables.
- APUs y presupuestos publicados son inmutables; una modificación crea una nueva versión o revisión.
- Los registros se archivan, no se eliminan físicamente desde la interfaz.
- Toda mutación, publicación, recálculo y exportación genera `audit_events` con actor `local-admin`.
- La primera demo no tiene autenticación, importador IFC/Revit, cronograma, compras ni gestión municipal.
- El Excel entregado es fixture de validación, no plantilla ni fuente del modelo.
- La UI está en español, optimizada para escritorio y sigue la mesa técnica A aprobada.

---

## File Map

```text
backend/
  pyproject.toml
  Dockerfile
  alembic.ini
  app/
    main.py
    core/{config,database,errors,models,audit}.py
    projects/{models,schemas,repository,service,router}.py
    resources/{models,schemas,repository,service,router}.py
    apus/{models,schemas,repository,service,router}.py
    budgets/{models,schemas,repository,service,router,export}.py
    costs/{money,calculator,schemas}.py
  migrations/{env.py,versions/0001_initial.py}
  tests/{conftest,test_health,test_money,test_projects,test_resources,test_apus,test_budgets,test_export}.py
frontend/
  package.json
  vite.config.ts
  Dockerfile
  src/
    app/{App,router,queryClient}.tsx
    shared/{api,format,types}.ts
    shared/components/{AppShell,DataTable,Drawer,Money,StatusBadge,Toast}.tsx
    modules/projects/{ProjectsPage,ProjectDrawer}.tsx
    modules/resources/{ResourcesPage,ResourceDrawer,PricesPanel}.tsx
    modules/apus/{ApusPage,ApuEditor,ApuComponentsTable}.tsx
    modules/budgets/{BudgetsPage,BudgetEditor,CostSummary,AuditTimeline}.tsx
    styles/{tokens,global,components}.css
  tests/{setup,app,apu-editor,budget-editor}.test.tsx
  e2e/cost-flow.spec.ts
docker-compose.yml
.env.example
README.md
```

### Task 1: Backend executable and health contract

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/__init__.py`
- Create: `backend/app/main.py`
- Create: `backend/app/core/config.py`
- Create: `backend/app/core/database.py`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_health.py`

**Interfaces:**
- Produces: `create_app() -> FastAPI`, `Settings`, `get_session() -> Iterator[Session]`.

- [ ] **Step 1: Write the failing health test**

```python
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "arquiplanet-costos"}
```

- [ ] **Step 2: Run the test and confirm collection or import fails**

Run: `cd backend && python -m pytest tests/test_health.py -v`
Expected: FAIL because `app.main` does not exist.

- [ ] **Step 3: Add dependencies and the minimal app factory**

```python
def create_app() -> FastAPI:
    app = FastAPI(title="Arquiplanet Costos", version="0.1.0")

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "arquiplanet-costos"}

    return app

app = create_app()
```

Declare runtime dependencies for FastAPI, Uvicorn, SQLAlchemy, psycopg, Alembic, Pydantic Settings and openpyxl; declare pytest, httpx and Hypothesis as development dependencies.

- [ ] **Step 4: Run the test**

Run: `cd backend && python -m pytest tests/test_health.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend
git commit -m "feat: bootstrap FastAPI backend"
```

### Task 2: Exact cost calculation kernel

**Files:**
- Create: `backend/app/costs/__init__.py`
- Create: `backend/app/costs/money.py`
- Create: `backend/app/costs/calculator.py`
- Create: `backend/app/costs/schemas.py`
- Create: `backend/tests/test_money.py`

**Interfaces:**
- Produces: `round_cents(value: Decimal) -> int`, `component_total(unit_price_cents: int, coefficient: Decimal, waste_rate: Decimal) -> int`, `item_total(unit_price_cents: int, quantity: Decimal) -> int`, `percentage_total(base_cents: int, rate: Decimal) -> int`.

- [ ] **Step 1: Write exact rounding and formula tests**

```python
def test_component_rounds_half_up():
    assert component_total(625, Decimal("0.333"), Decimal("0.050000")) == 219

def test_budget_item_uses_decimal_quantity():
    assert item_total(11832, Decimal("2.750000")) == 32538

def test_percentage_uses_decimal_rate():
    assert percentage_total(3196527, Decimal("0.130000")) == 415549
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd backend && python -m pytest tests/test_money.py -v`
Expected: FAIL because the calculator functions do not exist.

- [ ] **Step 3: Implement the pure calculator**

```python
CENT = Decimal("1")

def round_cents(value: Decimal) -> int:
    return int(value.quantize(CENT, rounding=ROUND_HALF_UP))

def component_total(unit_price_cents: int, coefficient: Decimal, waste_rate: Decimal) -> int:
    return round_cents(Decimal(unit_price_cents) * coefficient * (Decimal("1") + waste_rate))

def item_total(unit_price_cents: int, quantity: Decimal) -> int:
    return round_cents(Decimal(unit_price_cents) * quantity)

def percentage_total(base_cents: int, rate: Decimal) -> int:
    return round_cents(Decimal(base_cents) * rate)
```

```python
class AdjustmentResult(BaseModel):
    name: str
    amount_cents: int

class ApuCalculation(BaseModel):
    component_totals_cents: list[int]
    direct_cost_cents: int

class BudgetCalculation(BaseModel):
    direct_cents: int
    adjustments: list[AdjustmentResult]
    total_cents: int
```

- [ ] **Step 4: Run unit and property tests**

Run: `cd backend && python -m pytest tests/test_money.py -v`
Expected: PASS, including properties that reject negative prices and prove deterministic integer outputs.

- [ ] **Step 5: Commit**

```bash
git add backend/app/costs backend/tests/test_money.py
git commit -m "feat: add exact cost calculator"
```

### Task 3: PostgreSQL schema, versioning and audit foundation

**Files:**
- Create: `backend/app/core/models.py`
- Create: `backend/app/core/audit.py`
- Create: `backend/app/projects/models.py`
- Create: `backend/app/resources/models.py`
- Create: `backend/app/apus/models.py`
- Create: `backend/app/budgets/models.py`
- Create: `backend/alembic.ini`
- Create: `backend/migrations/env.py`
- Create: `backend/migrations/versions/0001_initial.py`
- Create: `backend/tests/test_schema.py`

**Interfaces:**
- Produces: `Base`, `TimestampMixin`, `ArchiveMixin`, `VersionMixin`, `AuditEvent`, and all ORM entities named in the design spec.

- [ ] **Step 1: Write schema invariant tests**

```python
def test_published_entities_have_versions(session):
    assert hasattr(ApuVersion, "row_version")
    assert hasattr(Budget, "row_version")

def test_money_columns_are_bigint():
    assert isinstance(ResourcePrice.__table__.c.amount_cents.type, BigInteger)
```

- [ ] **Step 2: Run and confirm missing models**

Run: `cd backend && python -m pytest tests/test_schema.py -v`
Expected: FAIL because ORM models and migrations do not exist.

- [ ] **Step 3: Define focused ORM models**

Use UUID primary keys, timezone-aware timestamps, `NUMERIC(18,6)` technical values, `BIGINT` money and explicit foreign keys. Define enums for resource category and draft/published/archived states. Add `external_references`, `classification_references` and `quantity_measurements` without routers.

The migration creates exactly these tables: `projects`, `units`, `resources`, `resource_prices`, `apus`, `apu_versions`, `apu_components`, `budgets`, `budget_sections`, `budget_items`, `budget_adjustments`, `audit_events`, `external_references`, `classification_references` and `quantity_measurements`.

```python
class ResourcePrice(Base, TimestampMixin):
    __tablename__ = "resource_prices"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id"), index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    valid_from: Mapped[date]
    valid_to: Mapped[date | None]
    source: Mapped[str]
    supplier: Mapped[str | None]
    canton: Mapped[str | None]
```

- [ ] **Step 4: Generate and apply the initial migration**

Run: `cd backend && alembic upgrade head`
Expected: all domain tables and constraints are created.

- [ ] **Step 5: Run schema tests**

Run: `cd backend && python -m pytest tests/test_schema.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app backend/migrations backend/alembic.ini backend/tests/test_schema.py
git commit -m "feat: add versioned cost schema"
```

### Task 4: Error contract and append-only audit service

**Files:**
- Create: `backend/app/core/errors.py`
- Modify: `backend/app/core/audit.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_audit.py`

**Interfaces:**
- Produces: `DomainError(code, message, field, status_code)`, `write_audit_event(session, *, entity_type, entity_id, action, before, after, reason=None, correlation_id) -> AuditEvent` and `GET /api/v1/audit` with entity filters.

- [ ] **Step 1: Test structured errors and transactional audit**

```python
def test_domain_error_contract(client):
    response = client.get("/api/v1/projects/not-a-uuid")
    assert response.status_code == 422
    assert set(response.json()["error"]) >= {"code", "message", "correlation_id"}

def test_audit_is_rolled_back_with_failed_mutation(session):
    with pytest.raises(DomainError):
        perform_invalid_mutation(session)
    assert session.query(AuditEvent).count() == 0
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd backend && python -m pytest tests/test_audit.py -v`
Expected: FAIL because handlers and writer do not exist.

- [ ] **Step 3: Implement exception handlers and audit writer**

Store JSON-safe `before` and `after` snapshots, actor `local-admin`, UTC timestamp and request correlation. Register FastAPI handlers for 404, 409, 422 and unexpected 500 errors.

```python
class DomainError(Exception):
    def __init__(self, code: str, message: str, *, status_code: int = 422, field: str | None = None):
        self.code, self.message, self.status_code, self.field = code, message, status_code, field

@app.exception_handler(DomainError)
async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    correlation_id = request.state.correlation_id
    return JSONResponse(exc.status_code, {"error": {"code": exc.code, "message": exc.message, "field": exc.field, "correlation_id": correlation_id}})

def write_audit_event(session: Session, **payload: Any) -> AuditEvent:
    event = AuditEvent(actor="local-admin", **payload)
    session.add(event)
    return event
```

- [ ] **Step 4: Run tests**

Run: `cd backend && python -m pytest tests/test_audit.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core backend/app/main.py backend/tests/test_audit.py
git commit -m "feat: add audit and error contracts"
```

### Task 5: Projects, units, resources and historical prices API

**Files:**
- Create: `backend/app/projects/{schemas,repository,service,router}.py`
- Create: `backend/app/resources/{schemas,repository,service,router}.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_projects.py`
- Create: `backend/tests/test_resources.py`

**Interfaces:**
- Produces: `/api/v1/projects`, `/api/v1/units`, `/api/v1/resources`, `/api/v1/resources/{id}/prices` CRUD/list endpoints and `suggest_prices(resource_id, project_date, location)`.

- [ ] **Step 1: Write API tests for CRUD, archive and price suggestion**

```python
def test_price_suggestion_prioritizes_canton(client, seeded_resource):
    response = client.get(f"/api/v1/resources/{seeded_resource}/prices/suggestions", params={"base_date": "2026-07-31", "canton": "Cuenca"})
    assert response.status_code == 200
    assert response.json()[0]["canton"] == "Cuenca"

def test_archive_does_not_delete_resource(client, seeded_resource):
    assert client.post(f"/api/v1/resources/{seeded_resource}/archive").status_code == 200
    assert client.get(f"/api/v1/resources/{seeded_resource}?include_archived=true").status_code == 200
```

- [ ] **Step 2: Run and confirm 404/failure**

Run: `cd backend && python -m pytest tests/test_projects.py tests/test_resources.py -v`
Expected: FAIL because routers are absent.

- [ ] **Step 3: Implement schemas, repositories and services**

Validate unique human codes, positive cent prices, valid date ranges and exact base-unit matching. Price suggestions filter by validity and order exact canton, province, country, then capture date descending. Every mutation calls `write_audit_event` in the same session.

```python
def location_rank(price: ResourcePrice, project: Project) -> tuple[int, date]:
    rank = 0 if price.canton == project.canton else 1 if price.province == project.province else 2
    return rank, date.max - (price.captured_at.date() - date.min)

def create_resource(session: Session, data: ResourceCreate, correlation_id: UUID) -> Resource:
    resource = Resource(**data.model_dump())
    session.add(resource)
    session.flush()
    write_audit_event(session, entity_type="resource", entity_id=resource.id, action="create", before=None, after=data.model_dump(mode="json"), correlation_id=correlation_id)
    session.commit()
    return resource
```

- [ ] **Step 4: Register routers and run tests**

Run: `cd backend && python -m pytest tests/test_projects.py tests/test_resources.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/projects backend/app/resources backend/app/main.py backend/tests
git commit -m "feat: add resource and price banks"
```

### Task 6: APU drafting, calculation, versioning and publication

**Files:**
- Create: `backend/app/apus/{schemas,repository,service,router}.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_apus.py`

**Interfaces:**
- Produces: APU list/create, draft component editing, recalculation, duplication and publication endpoints; `calculate_apu(version_id) -> ApuCalculation`.

- [ ] **Step 1: Write the vertical APU test**

```python
def test_publish_apu_freezes_exact_prices(client, resource_with_price):
    apu = create_apu_with_component(client, resource_with_price, coefficient="2.750000", waste_rate="0.050000")
    published = client.post(f"/api/v1/apus/{apu['id']}/versions/{apu['version_id']}/publish")
    assert published.status_code == 200
    assert published.json()["status"] == "published"
    assert client.patch(f"/api/v1/apus/{apu['id']}/versions/{apu['version_id']}", json={"notes": "cambio"}).status_code == 409
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd backend && python -m pytest tests/test_apus.py -v`
Expected: FAIL because the APU router is absent.

- [ ] **Step 3: Implement APU services**

Require an explicitly selected `resource_price_id` for every component, copy its cent value into the component, compute line totals through `costs.calculator`, increment `row_version` on writes and lock the version row during publication. Duplication clones a published version into a new draft with a sequential version number.

```python
def recalculate_apu(version: ApuVersion) -> int:
    for component in version.components:
        component.subtotal_cents = component_total(
            component.unit_price_cents,
            component.consumption_coefficient,
            component.waste_rate,
        )
    version.direct_cost_cents = sum(component.subtotal_cents for component in version.components)
    return version.direct_cost_cents

def publish_apu(session: Session, version_id: UUID, expected_version: int) -> ApuVersion:
    version = session.scalar(select(ApuVersion).where(ApuVersion.id == version_id).with_for_update())
    require_editable(version, expected_version)
    require_complete_components(version)
    recalculate_apu(version)
    version.status = "published"
    version.published_at = utcnow()
    session.commit()
    return version
```

- [ ] **Step 4: Run APU and money tests**

Run: `cd backend && python -m pytest tests/test_apus.py tests/test_money.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/apus backend/app/main.py backend/tests/test_apus.py
git commit -m "feat: add versioned APU workflow"
```

### Task 7: Budget sections, rubros, adjustments and summary

**Files:**
- Create: `backend/app/budgets/{schemas,repository,service,router}.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_budgets.py`

**Interfaces:**
- Produces: budget/revision CRUD, section tree, items, ordered adjustments, recalculation, summary and publication endpoints; `calculate_budget(budget_id) -> BudgetCalculation`.

- [ ] **Step 1: Write the full budget calculation test**

```python
def test_budget_summary_separates_direct_indirect_and_tax(client, published_apu):
    budget = create_budget(client, published_apu, quantity="2.750000")
    add_adjustment(client, budget, name="Indirectos", rate="0.120000", base="direct")
    add_adjustment(client, budget, name="IVA", rate="0.130000", base="direct_plus_previous")
    summary = client.post(f"/api/v1/budgets/{budget}/recalculate").json()
    assert summary["total_cents"] == summary["direct_cents"] + sum(a["amount_cents"] for a in summary["adjustments"])
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd backend && python -m pytest tests/test_budgets.py -v`
Expected: FAIL because the budget router is absent.

- [ ] **Step 3: Implement hierarchy and calculations**

Reject cyclic sections, require a published `apu_version_id`, snapshot its unit price, calculate item lines before ordered adjustments, group summary totals by section and resource category, and freeze all rows on publication. A revision duplicates the published aggregate and links `previous_budget_id`.

```python
def recalculate_budget(budget: Budget) -> BudgetCalculation:
    direct = 0
    for section in budget.sections:
        for item in section.items:
            item.subtotal_cents = item_total(item.unit_price_cents, item.quantity)
            direct += item.subtotal_cents
    running = direct
    lines: list[AdjustmentResult] = []
    for adjustment in sorted(budget.adjustments, key=attrgetter("sort_order")):
        base = direct if adjustment.base == "direct" else running
        amount = percentage_total(base, adjustment.rate) if adjustment.kind == "percentage" else adjustment.fixed_cents
        adjustment.amount_cents = amount
        running += amount
        lines.append(AdjustmentResult(name=adjustment.name, amount_cents=amount))
    return BudgetCalculation(direct_cents=direct, adjustments=lines, total_cents=running)
```

- [ ] **Step 4: Run budget, APU and calculator tests**

Run: `cd backend && python -m pytest tests/test_budgets.py tests/test_apus.py tests/test_money.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/budgets backend/app/main.py backend/tests/test_budgets.py
git commit -m "feat: add auditable budgets"
```

### Task 8: Deterministic Excel export

**Files:**
- Create: `backend/app/budgets/export.py`
- Modify: `backend/app/budgets/router.py`
- Create: `backend/tests/test_export.py`

**Interfaces:**
- Produces: `build_budget_workbook(budget_id, session) -> bytes` and `GET /api/v1/budgets/{id}/export.xlsx`.

- [ ] **Step 1: Write workbook contract tests**

```python
def test_export_contains_official_values_and_traceability(client, published_budget):
    response = client.get(f"/api/v1/budgets/{published_budget}/export.xlsx")
    workbook = load_workbook(BytesIO(response.content), data_only=True)
    assert workbook.sheetnames == ["Resumen", "Presupuesto", "APUs", "Recursos", "Trazabilidad"]
    assert workbook["Resumen"]["B8"].value == published_budget.total_cents / 100
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd backend && python -m pytest tests/test_export.py -v`
Expected: FAIL because the export endpoint is absent.

- [ ] **Step 3: Build a value-only workbook**

Write numeric cells, currency formats, filters, frozen headers and readable widths. Add project/revision/calculation metadata and compute SHA-256 before recording an `export` audit event.

```python
def build_budget_workbook(budget: Budget) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title in ["Resumen", "Presupuesto", "APUs", "Recursos", "Trazabilidad"]:
        workbook.create_sheet(title)
    write_summary(workbook["Resumen"], budget)
    write_items(workbook["Presupuesto"], budget)
    write_apus(workbook["APUs"], budget)
    write_resources(workbook["Recursos"], budget)
    write_trace(workbook["Trazabilidad"], budget)
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()
```

- [ ] **Step 4: Run export tests**

Run: `cd backend && python -m pytest tests/test_export.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/budgets backend/tests/test_export.py
git commit -m "feat: export traceable budgets to Excel"
```

### Task 9: React application shell and API client

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/index.html`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tsconfig.json`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/app/{App,router,queryClient}.tsx`
- Create: `frontend/src/shared/{api,format,types}.ts`
- Create: `frontend/src/shared/components/{AppShell,DataTable,Drawer,Money,StatusBadge,Toast}.tsx`
- Create: `frontend/src/styles/{tokens,global,components}.css`
- Create: `frontend/tests/{setup,app}.test.tsx`

**Interfaces:**
- Produces: typed `api.get/post/patch`, shared domain types, Spanish navigation shell and reusable technical-table components.

- [ ] **Step 1: Write the shell test**

```tsx
it("shows the approved technical navigation", () => {
  render(<App />)
  for (const label of ["Proyectos", "Recursos", "Precios", "APUs", "Presupuestos", "Historial"]) {
    expect(screen.getByText(label)).toBeInTheDocument()
  }
})
```

- [ ] **Step 2: Install and run tests to confirm failure**

Run: `cd frontend && npm install && npm test -- --run`
Expected: FAIL because the app shell is absent.

- [ ] **Step 3: Implement the mesa técnica shell**

Use CSS variables for deep green, warm neutral surfaces and copper accent; provide visible focus, 44 px primary controls, table overflow, semantic labels and reduced-motion support. Configure routes for every approved module and TanStack Query with explicit error toasts.

```tsx
const navigation = [
  ["Proyectos", "/projects"], ["Recursos", "/resources"], ["Precios", "/prices"],
  ["APUs", "/apus"], ["Presupuestos", "/budgets"], ["Historial", "/audit"],
] as const

export function AppShell() {
  return <div className="app-shell">
    <aside><strong>ARQUIPLANET</strong><nav>{navigation.map(([label, to]) => <NavLink key={to} to={to}>{label}</NavLink>)}</nav></aside>
    <main><ProjectContextBar /><Outlet /></main>
    <ToastViewport />
  </div>
}
```

- [ ] **Step 4: Run tests and production build**

Run: `cd frontend && npm test -- --run && npm run build`
Expected: PASS and a generated `dist/`.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat: add technical React workspace"
```

### Task 10: Project, resource and price screens

**Files:**
- Create: `frontend/src/modules/projects/{ProjectsPage,ProjectDrawer}.tsx`
- Create: `frontend/src/modules/resources/{ResourcesPage,ResourceDrawer,PricesPanel}.tsx`
- Create: `frontend/tests/resources.test.tsx`

**Interfaces:**
- Consumes: typed API client and shared table/drawer components.
- Produces: project selector and CRUD screens for resources and price history.

- [ ] **Step 1: Test cent and decimal-safe form payloads**

```tsx
it("sends 1025 cents for a displayed price of 10,25", async () => {
  render(<ResourceDrawer resource={resource} />)
  await user.type(screen.getByLabelText("Precio"), "10,25")
  await user.click(screen.getByRole("button", { name: "Guardar precio" }))
  expect(api.post).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ amount_cents: 1025 }))
})
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd frontend && npm test -- --run tests/resources.test.tsx`
Expected: FAIL because pages are absent.

- [ ] **Step 3: Implement lists, filters, drawers and empty states**

Show project location/date, resource category/unit/status, price validity/source/supplier/location and archive confirmation. Parse localized money without floating-point arithmetic.

```ts
export function parseUsdCents(raw: string): number {
  const normalized = raw.trim().replace(/\s/g, "").replace(/\./g, "").replace(",", ".")
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) throw new Error("Ingresa un valor monetario válido")
  const [whole, fraction = ""] = normalized.split(".")
  return Number(BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0")))
}

export function formatUsd(cents: number): string {
  return new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" }).format(cents / 100)
}
```

- [ ] **Step 4: Run frontend tests**

Run: `cd frontend && npm test -- --run`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules frontend/tests
git commit -m "feat: add project and resource screens"
```

### Task 11: APU bank and component editor

**Files:**
- Create: `frontend/src/modules/apus/{ApusPage,ApuEditor,ApuComponentsTable}.tsx`
- Create: `frontend/tests/apu-editor.test.tsx`

**Interfaces:**
- Produces: searchable APU bank, draft editor, price selector, calculation breakdown, duplicate and publish actions.

- [ ] **Step 1: Test publication and immutable state**

```tsx
it("locks component controls after publishing", async () => {
  render(<ApuEditor apuId="apu-1" />)
  await user.click(await screen.findByRole("button", { name: "Publicar APU" }))
  expect(await screen.findByText("Publicado")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "Agregar componente" })).toBeDisabled()
})
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd frontend && npm test -- --run tests/apu-editor.test.tsx`
Expected: FAIL because the editor is absent.

- [ ] **Step 3: Implement the editor**

Use a dense editable table with resource, category, exact price record, coefficient, waste, performance, subtotal and validation. Recalculate on explicit save, show warnings separately and require confirmation before publication.

```tsx
const publishMutation = useMutation({
  mutationFn: () => api.post(`/apus/${apuId}/versions/${version.id}/publish`, { row_version: version.row_version }),
  onSuccess: async () => queryClient.invalidateQueries({ queryKey: ["apu", apuId] }),
})

const locked = version.status === "published"
return <ApuComponentsTable components={version.components} disabled={locked} onChange={saveComponent} />
```

- [ ] **Step 4: Run tests and build**

Run: `cd frontend && npm test -- --run && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/apus frontend/tests/apu-editor.test.tsx
git commit -m "feat: add APU technical editor"
```

### Task 12: Budget workspace, cost summary and audit timeline

**Files:**
- Create: `frontend/src/modules/budgets/{BudgetsPage,BudgetEditor,CostSummary,AuditTimeline}.tsx`
- Create: `frontend/tests/budget-editor.test.tsx`

**Interfaces:**
- Produces: section/rubro editor, ordered adjustments, publish/revision actions, summary cards, audit timeline and Excel download.

- [ ] **Step 1: Test the complete visible total contract**

```tsx
it("shows direct, indirect, tax and total independently", async () => {
  render(<BudgetEditor budgetId="budget-1" />)
  expect(await screen.findByText("Costos directos")).toBeInTheDocument()
  expect(screen.getByText("Indirectos")).toBeInTheDocument()
  expect(screen.getByText("Impuestos")).toBeInTheDocument()
  expect(screen.getByText("Total estimado")).toBeInTheDocument()
})
```

- [ ] **Step 2: Run and confirm failure**

Run: `cd frontend && npm test -- --run tests/budget-editor.test.tsx`
Expected: FAIL because the budget workspace is absent.

- [ ] **Step 3: Implement budget and audit views**

Render a collapsible section tree beside the rubro table, provide APU version selection and decimal quantity input, order adjustment rows, freeze the published view and download the endpoint response as the server-provided filename.

```tsx
async function downloadBudget(budgetId: string) {
  const response = await api.raw(`/budgets/${budgetId}/export.xlsx`)
  const blob = await response.blob()
  const filename = response.headers.get("content-disposition")?.match(/filename="(.+)"/)?.[1] ?? "presupuesto.xlsx"
  const url = URL.createObjectURL(blob)
  const anchor = Object.assign(document.createElement("a"), { href: url, download: filename })
  anchor.click()
  URL.revokeObjectURL(url)
}
```

- [ ] **Step 4: Run tests and build**

Run: `cd frontend && npm test -- --run && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/budgets frontend/tests/budget-editor.test.tsx
git commit -m "feat: add budget cost workspace"
```

### Task 13: Docker, seed data, end-to-end flow and operator documentation

**Files:**
- Create: `backend/Dockerfile`
- Create: `frontend/Dockerfile`
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `backend/app/core/seed.py`
- Create: `frontend/playwright.config.ts`
- Create: `frontend/e2e/cost-flow.spec.ts`
- Modify: `README.md`
- Modify: `.gitignore`

**Interfaces:**
- Produces: `docker compose up --build`, deterministic demo seed and full 10-step browser verification.

- [ ] **Step 1: Write the failing end-to-end scenario**

```ts
test("completes project to Excel workflow", async ({ page }) => {
  await page.goto("/")
  await page.getByRole("button", { name: "Nuevo proyecto" }).click()
  await page.getByLabel("Nombre").fill("Casa Bellavista")
  await page.getByLabel("Cantón").fill("Cuenca")
  await page.getByLabel("Fecha base").fill("2026-07-31")
  await page.getByRole("button", { name: "Guardar proyecto" }).click()
  await expect(page.getByText("Casa Bellavista")).toBeVisible()

  await page.getByRole("link", { name: "Recursos" }).click()
  await page.getByRole("button", { name: "Nuevo recurso" }).click()
  await page.getByLabel("Código").fill("MAT-001")
  await page.getByLabel("Nombre").fill("Cemento Portland")
  await page.getByLabel("Categoría").selectOption("material")
  await page.getByLabel("Unidad").selectOption("saco")
  await page.getByRole("button", { name: "Guardar recurso" }).click()
  await page.getByRole("button", { name: "Registrar precio" }).click()
  await page.getByLabel("Precio").fill("8,70")
  await page.getByLabel("Fuente").fill("Proveedor demo")
  await page.getByRole("button", { name: "Guardar precio" }).click()

  await page.getByRole("link", { name: "APUs" }).click()
  await page.getByRole("button", { name: "Nuevo APU" }).click()
  await page.getByLabel("Código").fill("APU-001")
  await page.getByLabel("Nombre").fill("Hormigón simple")
  await page.getByLabel("Unidad de salida").selectOption("m3")
  await page.getByRole("button", { name: "Guardar APU" }).click()
  await page.getByRole("button", { name: "Agregar componente" }).click()
  await page.getByLabel("Recurso").selectOption({ label: "Cemento Portland" })
  await page.getByLabel("Precio registrado").selectOption({ index: 1 })
  await page.getByLabel("Coeficiente").fill("7,200000")
  await page.getByRole("button", { name: "Guardar componente" }).click()
  await page.getByRole("button", { name: "Publicar APU" }).click()
  await page.getByRole("button", { name: "Confirmar publicación" }).click()

  await page.getByRole("link", { name: "Presupuestos" }).click()
  await page.getByRole("button", { name: "Nuevo presupuesto" }).click()
  await page.getByLabel("Nombre").fill("Presupuesto Casa Bellavista")
  await page.getByRole("button", { name: "Guardar presupuesto" }).click()
  await page.getByRole("button", { name: "Nueva sección" }).click()
  await page.getByLabel("Código de sección").fill("01")
  await page.getByLabel("Nombre de sección").fill("Estructura")
  await page.getByRole("button", { name: "Guardar sección" }).click()
  await page.getByRole("button", { name: "Nuevo rubro" }).click()
  await page.getByLabel("APU publicado").selectOption({ label: /Hormigón simple/ })
  await page.getByLabel("Cantidad").fill("2,750000")
  await page.getByRole("button", { name: "Guardar rubro" }).click()
  await page.getByRole("button", { name: "Publicar presupuesto" }).click()
  await page.getByRole("button", { name: "Confirmar publicación" }).click()

  const downloadPromise = page.waitForEvent("download")
  await page.getByRole("button", { name: "Exportar Excel" }).click()
  const download = await downloadPromise
  expect(await download.suggestedFilename()).toMatch(/Casa-Bellavista.*\.xlsx$/)
})
```

- [ ] **Step 2: Add container definitions and environment contract**

Use PostgreSQL 16 with a named volume and healthcheck, Python 3.12 for the API, Node 22 for the frontend build and an unprivileged web server. Backend startup waits for PostgreSQL and runs `alembic upgrade head`; seed runs only when `SEED_DEMO=true`.

```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-arquiplanet}
      POSTGRES_USER: ${POSTGRES_USER:-arquiplanet}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-arquiplanet_local}
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"]
    volumes: ["postgres_data:/var/lib/postgresql/data"]
  backend:
    build: ./backend
    depends_on:
      db: { condition: service_healthy }
    ports: ["8000:8000"]
  frontend:
    build: ./frontend
    depends_on: [backend]
    ports: ["5173:8080"]
volumes:
  postgres_data:
```

- [ ] **Step 3: Document exact local commands**

README must include prerequisites, environment copy, `docker compose up --build`, URLs, seed behavior, tests, migrations, backup of the volume and known v1 exclusions.

- [ ] **Step 4: Run all verification**

Run:

```bash
cd backend && python -m pytest -v --cov=app
cd ../frontend && npm test -- --run && npm run build
docker compose up --build -d
cd frontend && npx playwright test
docker compose restart db backend
curl http://localhost:8000/health
docker compose down
```

Expected: all backend/frontend/E2E tests pass, health returns `ok`, an exported workbook opens successfully, and persisted data remains after restart.

- [ ] **Step 5: Verify scope and forbidden patterns**

Run: a case-sensitive repository scan for uppercase planning markers plus `rg -n "\bfloat\b" backend frontend README.md`.
Expected: no planning markers, no official money field represented with floating point; explanatory test names are reviewed manually.

- [ ] **Step 6: Commit**

```bash
git add backend frontend docker-compose.yml .env.example README.md .gitignore
git commit -m "feat: complete Arquiplanet Costos demo"
```

### Task 14: Completion audit and GitHub publication

**Files:**
- Modify only files revealed by verification failures.

**Interfaces:**
- Produces: clean, tested branch synchronized with `JostinBB/Arquiplanet-Ibm`.

- [ ] **Step 1: Audit every acceptance condition against evidence**

Map the ten workflow steps, precision invariant, immutability, audit trail, Spanish errors, Excel sheets, restart persistence and one-command startup to a passing test or observed runtime result.

- [ ] **Step 2: Run the final clean-room checks**

Run: `git status --short`, full backend suite, frontend suite/build, Playwright and Docker health/persistence checks.
Expected: clean status after final commit and all commands successful.

- [ ] **Step 3: Push the implementation branch**

```bash
git push -u origin codex/arquiplanet-costos-mvp
```

- [ ] **Step 4: Merge only after the verified branch contains the complete demo**

Use a non-force merge into `main`, rerun smoke checks on `main`, and push `main`. Never overwrite remote history.
