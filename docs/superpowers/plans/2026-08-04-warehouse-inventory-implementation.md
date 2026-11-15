# Warehouse Inventory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an exact, auditable warehouse ledger with global, project and warehouse queries while excluding non-stock resources.

**Architecture:** A new `inventory` backend module owns warehouses, project associations, documents and signed movements. Balances are SQL aggregates over posted movements, never mutable rows. React exposes a single simple Almacén page with Existencias, Movimientos and Bodegas sections.

**Tech Stack:** FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, PostgreSQL/SQLite tests, React 19, TanStack Query, Vitest.

## Global Constraints

- Money is always `BIGINT` cents and Python/TypeScript integers; never `float`.
- Quantities use `NUMERIC(18,6)`, Python `Decimal` and decimal strings at the API boundary.
- Posted documents are immutable; corrections use a reversal document.
- A balance is the sum of signed movements belonging to posted documents.
- Technical IDs/codes never become required user inputs or normal visible labels.
- Inventory and `resource_prices` remain separate concepts.

---

### Task 1: Persist inventory policy and normalized warehouse ledger

**Files:**
- Create: `backend/app/inventory/__init__.py`
- Create: `backend/app/inventory/models.py`
- Create: `backend/migrations/versions/0006_inventory_warehouses.py`
- Create: `backend/tests/test_inventory_schema.py`
- Modify: `backend/app/resources/models.py`
- Modify: `backend/app/resources/schemas.py`
- Modify: `backend/app/resources/service.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/tests/test_migrations.py`

**Interfaces:**
- Produces: `Resource.inventory_policy`, `Warehouse`, `WarehouseProject`, `InventoryDocument`, `InventoryMovement`.
- Consumes: `Base`, `TimestampMixin`, `ArchiveMixin`, `VersionMixin`, location/project/resource/budget FKs.

- [ ] **Step 1: Write schema tests that fail before the models exist**

```python
def test_inventory_columns_use_exact_types():
    tables = Base.metadata.tables
    assert str(tables["inventory_movements"].c.quantity_delta.type) == "NUMERIC(18, 6)"
    assert isinstance(tables["inventory_movements"].c.unit_cost_cents.type, BigInteger)
    assert "inventory_policy" in tables["resources"].c

def test_project_delete_preserves_published_ledger_links():
    fk = next(iter(Base.metadata.tables["inventory_documents"].c.project_id.foreign_keys))
    assert fk.ondelete == "SET NULL"
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run: `python -m pytest tests/test_inventory_schema.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: collection or assertion failure because inventory models/tables do not exist.

- [ ] **Step 3: Define exact models and constraints**

```python
class Warehouse(Base, TimestampMixin, ArchiveMixin, VersionMixin):
    __tablename__ = "warehouses"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"))
    parish_id: Mapped[UUID | None] = mapped_column(ForeignKey("parishes.id", ondelete="RESTRICT"))
    address: Mapped[str | None] = mapped_column(Text)

class InventoryMovement(Base, TimestampMixin):
    __tablename__ = "inventory_movements"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("inventory_documents.id", ondelete="CASCADE"))
    warehouse_id: Mapped[UUID] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"))
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id", ondelete="RESTRICT"))
    budget_item_id: Mapped[UUID | None] = mapped_column(ForeignKey("budget_items.id", ondelete="SET NULL"))
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_cost_cents: Mapped[int | None] = mapped_column(BigInteger)
    total_cost_cents: Mapped[int | None] = mapped_column(BigInteger)
```

Add checks for allowed policy/type/status, nonzero `quantity_delta`, nonnegative cents, unique warehouse-project association and one partial unique default warehouse per project in PostgreSQL. Register the module in `core.models`.

- [ ] **Step 4: Add and test migration `0005 → 0006 → 0005`**

Migration defaults existing resources by category, using `stockable` for material, `non_stock` for labor/transport/equipment and `stockable` for auxiliary. The UI can later change equipment/auxiliary before their first posted movement.

Run: `python -m pytest tests/test_inventory_schema.py tests/test_migrations.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: exact types, FK actions and upgrade/downgrade tests pass.

- [ ] **Step 5: Commit**

```powershell
git add backend/app/inventory backend/app/resources backend/app/core/models.py backend/migrations/versions/0006_inventory_warehouses.py backend/tests/test_inventory_schema.py backend/tests/test_migrations.py
git commit -m "feat: add normalized warehouse ledger schema"
```

---

### Task 2: Implement inventory API, posting and balance protection

**Files:**
- Create: `backend/app/inventory/schemas.py`
- Create: `backend/app/inventory/repository.py`
- Create: `backend/app/inventory/calculator.py`
- Create: `backend/app/inventory/service.py`
- Create: `backend/app/inventory/router.py`
- Create: `backend/tests/test_inventory.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/projects/service.py`

**Interfaces:**
- Produces: `create_warehouse`, `create_document`, `add_movement`, `post_document`, `reverse_document`, `list_balances`.
- Produces routes under `/api/v1/warehouses` and `/api/v1/inventory`.
- Consumes models from Task 1 and existing `write_audit_event`, `DomainError`, `next_code`, `next_number`.

- [ ] **Step 1: Write failing API tests for the complete ledger cycle**

```python
def test_receipt_transfer_consumption_and_return_reconcile(client, inventory_seed):
    receipt = create_and_post(client, "receipt", [{"warehouse_id": inventory_seed.central_id,
        "resource_id": inventory_seed.material_id, "quantity_delta": "10.500000", "unit_cost_cents": 725}])
    transfer = create_and_post(client, "transfer", [
        {"warehouse_id": inventory_seed.central_id, "resource_id": inventory_seed.material_id, "quantity_delta": "-4.250000"},
        {"warehouse_id": inventory_seed.site_id, "resource_id": inventory_seed.material_id, "quantity_delta": "4.250000"},
    ])
    balances = client.get("/api/v1/inventory/balances").json()
    assert balance_of(balances, inventory_seed.central_id) == "6.250000"
    assert balance_of(balances, inventory_seed.site_id) == "4.250000"
    assert sum(Decimal(row["quantity"]) for row in balances) == Decimal("10.500000")

def test_non_stock_and_negative_balance_are_rejected(client, inventory_seed):
    assert add_labor_movement(client, inventory_seed).status_code == 422
    response = post_excess_consumption(client, inventory_seed)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVENTORY_INSUFFICIENT_STOCK"
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_inventory.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: 404 routes or missing module failures.

- [ ] **Step 3: Implement strict schemas and pure amount calculation**

```python
SIX_PLACES = Decimal("0.000001")

def normalize_quantity(value: Decimal) -> Decimal:
    if not value.is_finite() or value == 0 or value.quantize(SIX_PLACES) != value:
        raise ValueError("La cantidad debe ser distinta de cero y tener máximo seis decimales.")
    return value

def movement_total_cents(unit_cost_cents: int, quantity_delta: Decimal) -> int:
    return int((Decimal(unit_cost_cents) * abs(quantity_delta)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
```

Pydantic must use `extra="forbid"`, decimal strings, positive cent bounds and Spanish field errors.

- [ ] **Step 4: Implement transactional posting**

Lock involved warehouses in sorted UUID order, reload the draft document, validate movement shape, sum posted movements per warehouse/resource, reject a negative result, set status/posted time, audit and commit once. `reverse_document` creates a new draft with opposite deltas, posts it and marks the original `reversed` without editing its movements.

- [ ] **Step 5: Preserve the ledger during project deletion**

Before deleting a project, delete draft inventory documents and warehouse associations; published documents keep their movements while PostgreSQL sets their `project_id` to null.

- [ ] **Step 6: Run focused and regression tests**

Run: `python -m pytest tests/test_inventory.py tests/test_project_deletion.py tests/test_audit.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: all pass, including reversal, immutability, insufficient stock and project deletion.

- [ ] **Step 7: Commit**

```powershell
git add backend/app/inventory backend/app/main.py backend/app/projects/service.py backend/tests/test_inventory.py backend/tests/test_project_deletion.py backend/tests/test_audit.py
git commit -m "feat: post and query exact inventory movements"
```

---

### Task 3: Add the simple Almacén interface

**Files:**
- Create: `frontend/src/modules/inventory/InventoryPage.tsx`
- Create: `frontend/src/modules/inventory/BalanceTable.tsx`
- Create: `frontend/src/modules/inventory/MovementForm.tsx`
- Create: `frontend/src/modules/inventory/WarehousePanel.tsx`
- Create: `frontend/tests/inventory.test.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/shared/components/AppShell.tsx`
- Modify: `frontend/src/modules/resources/ResourcesPage.tsx`
- Modify: `frontend/src/styles/global.css`

**Interfaces:**
- Produces route `/inventory` labelled `Almacén`.
- Consumes inventory JSON routes from Task 2 and current `api`/TanStack Query patterns.

- [ ] **Step 1: Write failing interaction tests**

```tsx
it("consulta existencias por obra y bodega", async () => {
  renderInventory();
  expect(await screen.findByRole("heading", {name: "Almacén"})).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("Obra"), projectId);
  await user.selectOptions(screen.getByLabelText("Bodega"), siteWarehouseId);
  expect(api.get).toHaveBeenCalledWith(`/inventory/balances?project_id=${projectId}&warehouse_id=${siteWarehouseId}`);
  expect(await screen.findByText("4,250000 kg")).toBeInTheDocument();
});

it("no ofrece servicios dentro de una entrada", async () => {
  renderInventory();
  await user.click(screen.getByRole("button", {name: "Registrar entrada"}));
  expect(screen.queryByRole("option", {name: "Maestro albañil"})).not.toBeInTheDocument();
});
```

- [ ] **Step 2: Run tests and verify RED**

Run: `npm.cmd test -- --run tests/inventory.test.tsx`

Expected: missing page/component imports.

- [ ] **Step 3: Implement three focused views**

`Existencias` is the default and shows filters General/Obra/Bodega plus resource, available quantity and unit. `Movimientos` shows draft/posted/reversed records and primary actions “Registrar entrada”, “Enviar a obra”, “Registrar consumo” and “Registrar devolución”. `Bodegas` creates/archives named locations and associates them with projects.

Add a resource field labelled `Uso en almacén` with visible choices `Almacenable`, `Retornable`, `No almacenable`; use category defaults but never silently change an existing choice.

- [ ] **Step 4: Verify unit tests and production build**

Run:

```powershell
npm.cmd test -- --run tests/inventory.test.tsx tests/resources.test.tsx tests/app.test.tsx
npm.cmd run build
```

Expected: tests and TypeScript/Vite build pass.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/modules/inventory frontend/src/shared/types.ts frontend/src/app/App.tsx frontend/src/shared/components/AppShell.tsx frontend/src/modules/resources/ResourcesPage.tsx frontend/src/styles/global.css frontend/tests/inventory.test.tsx frontend/tests/resources.test.tsx frontend/tests/app.test.tsx
git commit -m "feat: add simple warehouse workflow"
```

---

### Task 4: Verify inventory end to end

**Files:**
- Modify only files already listed when verification exposes a defect.

**Interfaces:**
- Consumes Tasks 1–3.
- Produces regression evidence for schema, API, UI and exact calculations.

- [ ] **Step 1: Run complete backend tests with a private temp directory**

Run: `python -m pytest -q --basetemp .test-tmp -p no:cacheprovider`

Expected: zero failures; the previous Windows shared-temp permission errors do not occur.

- [ ] **Step 2: Run complete frontend tests and build**

Run: `npm.cmd test -- --run` then `npm.cmd run build`.

Expected: zero failures and no TypeScript errors.

- [ ] **Step 3: Check repository integrity**

Run: `git diff --check` and `git status --short`.

Expected: no whitespace errors and only intentional work for the next module.
