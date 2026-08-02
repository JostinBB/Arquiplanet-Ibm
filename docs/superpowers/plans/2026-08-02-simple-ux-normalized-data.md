# Simple UX and Normalized Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hide technical identifiers, normalize Azuay locations and work classifications, remember the last canton, and delete project-owned data safely without touching shared cost libraries.

**Architecture:** Alembic revision `0005` introduces normalized catalog tables, stable display numbers and explicit foreign-key actions. FastAPI keeps technical codes as an internal compatibility concern while exposing human labels and catalog-backed location fields; React consumes those contracts and stores only the last canton ID locally. Project deletion is transactional: budgets are removed first to satisfy historical APU references, then the project cascade removes project APUs and measurements, while audit evidence and shared data survive.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Pydantic 2, React 19, TypeScript, TanStack Query, Vitest, Testing Library, Playwright, Docker Compose.

## Global Constraints

- Money remains integer USD cents in `BIGINT`; one stored unit equals one cent.
- Quantities, coefficients, waste and performance remain `NUMERIC(18,6)` and never use `FLOAT`.
- Excel remains an import/export adapter and does not define domain table names or visible identifiers.
- Technical codes stay internal and must not appear in normal forms, lists, selectors, headings, search hints or success messages.
- Shared units, resources, resource prices and general APUs must survive project deletion.
- Every behavior change follows red-green-refactor and every task ends with a focused commit.
- Execute the plan in an isolated worktree created with `using-git-worktrees` before changing production code.

---

## File structure

### Backend additions

- `backend/app/locations/models.py`: normalized country, province, canton and parish entities.
- `backend/app/locations/schemas.py`: read contracts for location selectors.
- `backend/app/locations/repository.py`: ordered catalog queries and hierarchy validation.
- `backend/app/locations/router.py`: read-only `/locations` endpoints.
- `backend/app/locations/seed.py`: deterministic Ecuador, Azuay and canton seed data.
- `backend/app/locations/__init__.py`: package marker.
- `backend/app/core/catalog_models.py`: persisted work-classification catalog.
- `backend/migrations/versions/0005_normalize_locations_and_cascades.py`: data-preserving schema migration and downgrade.
- `backend/tests/test_locations.py`: catalog and hierarchy API tests.
- `backend/tests/test_project_deletion.py`: complete deletion graph tests.

### Backend modifications

- `backend/app/core/models.py`: register catalog/location models and set measurement deletion action.
- `backend/app/core/codes.py`: allocate a number once and derive internal code plus visible number.
- `backend/app/core/seed.py`: invoke catalog seed before demo seed and resolve IDs.
- `backend/app/main.py`: register the locations router.
- `backend/app/projects/{models,schemas,repository,service,router}.py`: normalized location, display number, automatic code and DELETE endpoint.
- `backend/app/resources/{models,schemas,service,repository}.py`: display number and normalized price location.
- `backend/app/apus/{models,schemas,repository,service}.py`: display number and classification FK while preserving the key in API responses.
- `backend/app/budgets/{models,schemas,repository,service,router,export}.py`: display number, automatic internal code and FK actions.
- `backend/app/imports/reference_budget.py`: put Excel identifiers in `external_references` and resolve normalized catalogs.
- `backend/tests/{conftest,test_schema,test_migrations,test_projects,test_resources,test_apus,test_budgets,test_reference_import,test_seed}.py`: contract and regression coverage.

### Frontend additions

- `frontend/src/shared/presentation.ts`: stable human entity labels and status/action wording.
- `frontend/src/modules/projects/lastCanton.ts`: versioned local-storage access with Cuenca fallback.
- `frontend/tests/projects.test.tsx`: project form, memory and deletion tests.

### Frontend modifications

- `frontend/src/shared/{types,api,catalogs}.ts`: normalized contracts and DELETE helper.
- `frontend/src/shared/components/{AppShell,PageHeader}.tsx`: remove technical coordinates and jargon.
- `frontend/src/modules/projects/ProjectsPage.tsx`: simple project form and delete confirmation.
- `frontend/src/modules/resources/{ResourcesPage,PricesPanel}.tsx`: hide codes and use catalog locations.
- `frontend/src/modules/apus/{ApusPage,ApuLibraryToolbar,ApuEditor,ApuComponentsTable}.tsx`: names-only selection and human version wording.
- `frontend/src/modules/budgets/{BudgetsPage,BudgetEditor,CostSummary,AuditTimeline}.tsx`: automatic codes and names-only traceability.
- `frontend/src/modules/audit/AuditPage.tsx`: human actions without UUID/correlation columns.
- `frontend/src/styles/global.css`: compact responsive layouts after technical columns are removed.
- `frontend/tests/{app,resources,apu-library,apu-editor,budget-editor}.test.tsx`: updated visible contracts.
- `frontend/e2e/cost-flow.spec.ts`: simple creation and cascade deletion journey.

---

### Task 1: Add normalized catalog models and migration `0005`

**Files:**
- Create: `backend/app/locations/__init__.py`
- Create: `backend/app/locations/models.py`
- Create: `backend/app/locations/seed.py`
- Create: `backend/app/core/catalog_models.py`
- Create: `backend/migrations/versions/0005_normalize_locations_and_cascades.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/app/projects/models.py`
- Modify: `backend/app/resources/models.py`
- Modify: `backend/app/apus/models.py`
- Modify: `backend/app/budgets/models.py`
- Test: `backend/tests/test_schema.py`
- Test: `backend/tests/test_migrations.py`

**Interfaces:**
- Produces: `Country`, `Province`, `Canton`, `Parish`, `WorkClassification`; `canton_id`, `parish_id`, `work_classification_id`, and `display_number` columns.
- Consumes: existing revision `0004`, `TimestampMixin`, current classification keys and legacy text locations.

- [ ] **Step 1: Write failing metadata and migration tests**

Add exact assertions:

```python
EXPECTED_TABLES |= {"countries", "provinces", "cantons", "parishes", "work_classifications"}

def test_normalized_location_columns_replace_transitive_text():
    project = Base.metadata.tables["projects"].c
    price = Base.metadata.tables["resource_prices"].c
    assert {"canton_id", "parish_id", "display_number"} <= set(project)
    assert not ({"country", "province", "canton", "parish"} & set(project))
    assert {"canton_id", "parish_id"} <= set(price)
    assert not ({"country", "province", "canton", "parish"} & set(price))

def test_classifications_are_foreign_keys_not_repeated_checks():
    assert "work_classification_id" in Base.metadata.tables["apus"].c
    assert "work_classification_id" in Base.metadata.tables["budget_sections"].c
    assert not any(c.name == "ck_apus_classification" for c in Base.metadata.tables["apus"].constraints)
```

Extend the migration test to upgrade `0004`, insert a Cuenca project and classified APU, upgrade `head`, then assert `version_num == "0005"`, non-null catalog FKs, deterministic display numbers, and removal of legacy location columns.

- [ ] **Step 2: Run the focused tests and verify RED**

Run:

```powershell
python -m pytest tests/test_schema.py tests/test_migrations.py -q
```

Expected: failures naming the five missing tables, missing FK columns and expected revision `0005`.

- [ ] **Step 3: Implement catalog models and deterministic seeds**

Use UUID primary keys and normalized uniqueness:

```python
class Canton(Base, TimestampMixin):
    __tablename__ = "cantons"
    __table_args__ = (UniqueConstraint("province_id", "name", name="uq_canton_province_name"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    province_id: Mapped[UUID] = mapped_column(ForeignKey("provinces.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)

class Parish(Base, TimestampMixin):
    __tablename__ = "parishes"
    __table_args__ = (UniqueConstraint("canton_id", "name", name="uq_parish_canton_name"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
```

Seed stable IDs with `uuid5(NAMESPACE_URL, "arquiplanet:location:<path>")`. Seed Ecuador, Azuay and all official Azuay cantons. Before removing text columns, insert every distinct legacy country/province/canton/parish combination with deterministic IDs so no pre-existing location is discarded. Seed the nine `work_classifications` with stable UUID, key, official name and sort order.

- [ ] **Step 4: Implement the data-preserving Alembic revision**

In `upgrade()` perform this order: create catalogs; seed deterministic rows; add nullable FK/display columns; backfill locations and classifications; backfill display numbers using `row_number() over (order by created_at, id)` per documented scope; replace old FKs with named actions; assert no null required values; make required columns non-null; remove repeated text/check columns. Use `batch_alter_table` for SQLite compatibility.

The final project shape is:

```python
canton_id = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), nullable=False)
parish_id = mapped_column(ForeignKey("parishes.id", ondelete="RESTRICT"), nullable=True)
display_number = mapped_column(Integer, nullable=False)
```

`downgrade()` must recreate text location/classification columns from joins before dropping new FKs/tables.

- [ ] **Step 5: Run migration tests both directions**

Run:

```powershell
python -m pytest tests/test_schema.py tests/test_migrations.py -q
python -m alembic upgrade head
python -m alembic current
```

Expected: all focused tests pass and Alembic prints `0005 (head)`.

- [ ] **Step 6: Commit**

```powershell
git add backend/app/locations backend/app/core/catalog_models.py backend/app/core/models.py backend/app/projects/models.py backend/app/resources/models.py backend/app/apus/models.py backend/app/budgets/models.py backend/migrations/versions/0005_normalize_locations_and_cascades.py backend/tests/test_schema.py backend/tests/test_migrations.py
git commit -m "feat: normalize location and classification data"
```

---

### Task 2: Expose location catalogs and normalized project/price contracts

**Files:**
- Create: `backend/app/locations/schemas.py`
- Create: `backend/app/locations/repository.py`
- Create: `backend/app/locations/router.py`
- Create: `backend/tests/test_locations.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/projects/schemas.py`
- Modify: `backend/app/projects/repository.py`
- Modify: `backend/app/projects/service.py`
- Modify: `backend/app/resources/schemas.py`
- Modify: `backend/app/resources/service.py`
- Modify: `backend/app/core/seed.py`
- Test: `backend/tests/test_projects.py`
- Test: `backend/tests/test_resources.py`

**Interfaces:**
- Produces: `GET /api/v1/locations/cantons?province=Azuay`, `GET /api/v1/locations/cantons/{id}/parishes`, `CantonRead`, `ParishRead`, `ProjectCreate(canton_id, parish_id)`, normalized `ResourcePriceCreate`.
- Consumes: Task 1 catalog models and stable Cuenca ID.

- [ ] **Step 1: Write failing API tests**

```python
def test_azuay_cantons_put_cuenca_first(client):
    response = client.get("/api/v1/locations/cantons", params={"province": "Azuay"})
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Cuenca"
    assert {item["name"] for item in response.json()} >= {"Cuenca", "Gualaceo", "Sígsig"}

def test_project_rejects_parish_from_another_canton(client, seeded_locations):
    response = client.post("/api/v1/projects", json={
        "name": "Casa sencilla", "canton_id": str(seeded_locations.cuenca_id),
        "parish_id": str(seeded_locations.other_parish_id), "base_date": "2026-08-02"
    })
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "La parroquia no pertenece a la ciudad seleccionada."
```

Update the price-ranking test to send `canton_id` and assert same-canton, same-province, Ecuador and unknown ordering.

- [ ] **Step 2: Run focused tests and verify RED**

Run:

```powershell
python -m pytest tests/test_locations.py tests/test_projects.py tests/test_resources.py -q
```

Expected: 404 for the catalog route and validation failures for missing normalized fields.

- [ ] **Step 3: Implement catalog queries and hierarchy validation**

```python
def validate_location(session: Session, canton_id: UUID, parish_id: UUID | None) -> tuple[Canton, Parish | None]:
    canton = session.get(Canton, canton_id)
    if canton is None:
        raise DomainError("CANTON_NOT_FOUND", "Selecciona una ciudad válida.", status_code=422, field="canton_id")
    parish = session.get(Parish, parish_id) if parish_id else None
    if parish is not None and parish.canton_id != canton.id:
        raise DomainError("PARISH_CANTON_MISMATCH", "La parroquia no pertenece a la ciudad seleccionada.", status_code=422, field="parish_id")
    return canton, parish
```

Order Cuenca first with a SQL `case`, then alphabetical name. Include `canton_name`, `province_name`, `country_name` and optional `parish_name` as read-only response fields assembled from relationships.

- [ ] **Step 4: Update project and price services**

Remove free-text country/province/canton/parish from creation schemas. Call `validate_location` on create and patch. Rank resource prices by `canton_id`, then the joined canton province, then country. Invoke location seed before `seed_demo()` creates its project and prices.

- [ ] **Step 5: Run focused and regression tests**

Run:

```powershell
python -m pytest tests/test_locations.py tests/test_projects.py tests/test_resources.py tests/test_seed.py -q
```

Expected: all tests pass with no warnings.

- [ ] **Step 6: Commit**

```powershell
git add backend/app/locations backend/app/main.py backend/app/projects backend/app/resources backend/app/core/seed.py backend/tests/test_locations.py backend/tests/test_projects.py backend/tests/test_resources.py backend/tests/test_seed.py
git commit -m "feat: add normalized Azuay location contracts"
```

---

### Task 3: Generate hidden codes and stable display numbers server-side

**Files:**
- Modify: `backend/app/core/codes.py`
- Modify: `backend/app/projects/schemas.py`
- Modify: `backend/app/projects/service.py`
- Modify: `backend/app/resources/schemas.py`
- Modify: `backend/app/resources/service.py`
- Modify: `backend/app/apus/schemas.py`
- Modify: `backend/app/apus/service.py`
- Modify: `backend/app/budgets/schemas.py`
- Modify: `backend/app/budgets/service.py`
- Modify: `backend/app/imports/reference_budget.py`
- Test: `backend/tests/test_codes.py`
- Test: `backend/tests/test_projects.py`
- Test: `backend/tests/test_resources.py`
- Test: `backend/tests/test_apus.py`
- Test: `backend/tests/test_budgets.py`
- Test: `backend/tests/test_reference_import.py`

**Interfaces:**
- Produces: `next_number(session, namespace) -> int`, `human_number(number) -> str`, automatic `code`, immutable `display_number` and creation schemas without `code`.
- Consumes: Task 1 display-number columns and existing `CodeCounter` concurrency behavior.

- [ ] **Step 1: Write failing automatic-number tests**

```python
def test_project_creation_needs_no_code_and_returns_display_number(client, seeded_locations):
    first = client.post("/api/v1/projects", json={
        "name": "Proyecto uno", "canton_id": str(seeded_locations.cuenca_id), "base_date": "2026-08-02"
    })
    second = client.post("/api/v1/projects", json={
        "name": "Proyecto dos", "canton_id": str(seeded_locations.cuenca_id), "base_date": "2026-08-02"
    })
    assert first.status_code == second.status_code == 201
    assert [first.json()["display_number"], second.json()["display_number"]] == [1, 2]
    assert first.json()["code"].startswith("PRJ-")
```

Add equivalent resource, general/project APU and per-project budget numbering tests. Assert explicit `code` in any public POST yields `422` by setting Pydantic `extra="forbid"`.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m pytest tests/test_codes.py tests/test_projects.py tests/test_resources.py tests/test_apus.py tests/test_budgets.py -q
```

Expected: missing `display_number` and old project/budget code requirements.

- [ ] **Step 3: Allocate one counter value atomically**

```python
def next_number(session: Session, namespace: str) -> int:
    insert = _insert_for(session)
    statement = insert(CodeCounter).values(namespace=namespace, next_value=2).on_conflict_do_update(
        index_elements=[CodeCounter.namespace],
        set_={"next_value": CodeCounter.next_value + 1},
    ).returning(CodeCounter.next_value)
    return session.scalar(statement) - 1

def internal_code(prefix: str, display_number: int) -> str:
    return f"{prefix}-{display_number:04d}"
```

Use namespaces `project`, `resource`, `apu:general`, `apu:project:<uuid>` and `budget:<project_uuid>`. The unique budget tuple is `(project_id, display_number, revision_number)`, so a duplicated revision keeps the same friendly budget number while its `revision_number` changes. Imported external identifiers are recorded via `ExternalReference(system="excel", external_id=...)`; they do not replace `code` or `display_number`.

- [ ] **Step 4: Update create services and read schemas**

Set Pydantic create models to `ConfigDict(extra="forbid")`. Each service allocates `display_number`, derives the internal code and writes both in the same transaction. Duplication creates the next visible number only when it creates a new aggregate; a budget revision keeps its budget display number and changes only its human status/version wording.

- [ ] **Step 5: Verify import idempotency and all focused tests**

Run:

```powershell
python -m pytest tests/test_codes.py tests/test_projects.py tests/test_resources.py tests/test_apus.py tests/test_budgets.py tests/test_reference_import.py -q
```

Expected: all pass; reimport preserves IDs, display numbers and cent values.

- [ ] **Step 6: Commit**

```powershell
git add backend/app/core/codes.py backend/app/projects backend/app/resources backend/app/apus backend/app/budgets backend/app/imports/reference_budget.py backend/tests
git commit -m "feat: generate internal codes and human numbers"
```

---

### Task 4: Enforce safe project deletion and FK actions

**Files:**
- Create: `backend/tests/test_project_deletion.py`
- Modify: `backend/app/projects/service.py`
- Modify: `backend/app/projects/router.py`
- Modify: `backend/app/projects/models.py`
- Modify: `backend/app/apus/models.py`
- Modify: `backend/app/budgets/models.py`
- Modify: `backend/app/resources/models.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/tests/conftest.py`
- Modify: `backend/migrations/versions/0005_normalize_locations_and_cascades.py`

**Interfaces:**
- Produces: `delete_project(session, project_id, correlation_id) -> None` and `DELETE /api/v1/projects/{project_id}` returning 204.
- Consumes: normalized FKs and audit writer from earlier tasks.

- [ ] **Step 1: Write the failing cascade-isolation test**

Create one general APU/resource/price, one project, one project APU/version/component, one budget/section/item/adjustment and one measurement. Delete the project and assert:

```python
response = client.delete(f"/api/v1/projects/{project['id']}")
assert response.status_code == 204
assert session.get(Project, UUID(project["id"])) is None
assert session.scalar(select(func.count()).select_from(Budget)) == 0
assert session.scalar(select(func.count()).select_from(BudgetSection)) == 0
assert session.scalar(select(func.count()).select_from(BudgetItem)) == 0
assert session.scalar(select(func.count()).select_from(Apu).where(Apu.scope == "project")) == 0
assert session.get(Resource, UUID(resource["id"])) is not None
assert session.get(Apu, UUID(general_apu["id"])) is not None
assert any(event.action == "delete" for event in session.scalars(select(AuditEvent)))
```

Add a copied APU in another project and assert its `source_apu_id` becomes null when the source project is deleted.

- [ ] **Step 2: Enable SQLite foreign keys and verify RED**

In the test fixture register `PRAGMA foreign_keys=ON`, then run:

```powershell
python -m pytest tests/test_project_deletion.py -q
```

Expected: 405 for DELETE or integrity failures from missing FK actions.

- [ ] **Step 3: Add explicit database actions and passive deletes**

Use `ondelete="CASCADE"` for owned aggregates, `ondelete="SET NULL"` for `source_apu_id` and previous revision, and `ondelete="RESTRICT"` for shared units/resources/prices and budget-to-APU-version history. Set `passive_deletes=True` on ORM relationships that delegate child removal to PostgreSQL.

- [ ] **Step 4: Implement ordered transactional project deletion**

```python
def delete_project(session: Session, project_id: UUID, correlation_id: UUID) -> None:
    project = require_project(session, project_id, include_archived=True)
    summary = repository.project_delete_summary(session, project.id)
    write_audit_event(session, entity_type="project", entity_id=project.id, action="delete",
                      before=_project_snapshot(project), after={"deleted_children": summary},
                      correlation_id=correlation_id, reason="Eliminación definitiva")
    repository.delete_project_budgets(session, project.id)
    session.flush()  # removes budget items before version RESTRICT is checked
    session.delete(project)
    session.commit()
```

Map `IntegrityError` to `DomainError("PROJECT_DELETE_BLOCKED", "No se pudo eliminar el proyecto porque conserva datos relacionados.", status_code=409)` after rollback. The router returns `Response(status_code=204)`.

- [ ] **Step 5: Verify cascade behavior on SQLite and PostgreSQL**

Run:

```powershell
python -m pytest tests/test_project_deletion.py tests/test_projects.py tests/test_schema.py -q
docker compose exec backend python -m pytest tests/test_project_deletion.py -q
```

Expected: both engines pass and shared row counts remain unchanged.

- [ ] **Step 6: Commit**

```powershell
git add backend/app backend/migrations/versions/0005_normalize_locations_and_cascades.py backend/tests/conftest.py backend/tests/test_project_deletion.py backend/tests/test_projects.py backend/tests/test_schema.py
git commit -m "feat: delete project aggregates safely"
```

---

### Task 5: Add frontend human labels and last-canton persistence

**Files:**
- Create: `frontend/src/shared/presentation.ts`
- Create: `frontend/src/modules/projects/lastCanton.ts`
- Create: `frontend/tests/projects.test.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/shared/api.ts`

**Interfaces:**
- Produces: `entityLabel(kind, displayNumber)`, `readLastCanton(validIds, cuencaId)`, `saveLastCanton(id)`, `api.delete(path)` and normalized TypeScript types.
- Consumes: Task 2 and Task 3 API response shapes.

- [ ] **Step 1: Write failing pure-function tests**

```tsx
it("muestra numeración humana sin prefijos técnicos", () => {
  expect(entityLabel("Proyecto", 1)).toBe("Proyecto 01");
  expect(entityLabel("APU", 12)).toBe("APU 12");
});

it("usa Cuenca si el último cantón ya no existe", () => {
  localStorage.setItem("arquiplanet.last-canton.v1", "eliminado");
  expect(readLastCanton(new Set(["cuenca"]), "cuenca")).toBe("cuenca");
});
```

- [ ] **Step 2: Run the new test and verify RED**

Run:

```powershell
npm.cmd test -- --run tests/projects.test.tsx
```

Expected: module-not-found failures for both new helpers.

- [ ] **Step 3: Implement small, stable helpers**

```ts
const LAST_CANTON_KEY = "arquiplanet.last-canton.v1";

export function readLastCanton(validIds: Set<string>, cuencaId: string): string {
  const saved = window.localStorage.getItem(LAST_CANTON_KEY);
  return saved && validIds.has(saved) ? saved : cuencaId;
}

export function saveLastCanton(cantonId: string): void {
  window.localStorage.setItem(LAST_CANTON_KEY, cantonId);
}

export function entityLabel(kind: string, value: number): string {
  return `${kind} ${String(value).padStart(2, "0")}`;
}
```

Add `Canton`, `Parish`, location names and `display_number` to types. Add a DELETE request that handles 204 without parsing JSON.

- [ ] **Step 4: Run tests and verify GREEN**

Run:

```powershell
npm.cmd test -- --run tests/projects.test.tsx
```

Expected: helper and API tests pass.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/shared frontend/src/modules/projects/lastCanton.ts frontend/tests/projects.test.tsx
git commit -m "feat: add human labels and canton memory"
```

---

### Task 6: Simplify the Projects page and add deletion confirmation

**Files:**
- Modify: `frontend/src/modules/projects/ProjectsPage.tsx`
- Modify: `frontend/tests/projects.test.tsx`
- Modify: `frontend/src/styles/global.css`

**Interfaces:**
- Consumes: `Canton`, `Parish`, `entityLabel`, last-canton helpers and DELETE API from Task 5.
- Produces: names-only project list, normalized selector form and accessible destructive confirmation.

- [ ] **Step 1: Write failing interaction tests**

Mock `/locations/cantons` with Cuenca and Gualaceo, then assert:

```tsx
expect(screen.queryByLabelText("Código")).not.toBeInTheDocument();
expect(screen.getByLabelText("Ciudad")).toHaveValue(cuenca.id);
await user.selectOptions(screen.getByLabelText("Ciudad"), gualaceo.id);
await user.type(screen.getByLabelText("Nombre"), "Casa sencilla");
await user.click(screen.getByRole("button", {name: "Guardar proyecto"}));
expect(post).toHaveBeenCalledWith("/projects", expect.not.objectContaining({code: expect.anything()}));
expect(localStorage.getItem("arquiplanet.last-canton.v1")).toBe(gualaceo.id);
expect(screen.queryByText("PRJ-0001")).not.toBeInTheDocument();
```

For deletion, click `Eliminar Casa sencilla`, assert the dialog copy names APUs and budgets but not shared resources, confirm, and expect `api.delete("/projects/<id>")`.

- [ ] **Step 2: Run Projects tests and verify RED**

Run:

```powershell
npm.cmd test -- --run tests/projects.test.tsx
```

Expected: old code input/table and free-text canton cause failures.

- [ ] **Step 3: Implement the simple form and list**

Fetch cantons in parallel with projects. Resolve Cuenca by `name === "Cuenca"`; initialize the controlled canton once catalog data arrives; fetch parishes only for the chosen canton. Put indirects and description in a native `<details><summary>Opcional</summary>…</details>`. Show only label, name, `Canton, Azuay`, date and human status.

Use an accessible dialog or inline confirmation with two unique buttons: `Cancelar` and `Eliminar definitivamente`. Invalidate projects, APUs and budgets after deletion.

- [ ] **Step 4: Verify tests and mobile layout**

Run:

```powershell
npm.cmd test -- --run tests/projects.test.tsx
npm.cmd run lint
```

Expected: all project tests pass and lint exits 0.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/modules/projects/ProjectsPage.tsx frontend/tests/projects.test.tsx frontend/src/styles/global.css
git commit -m "feat: simplify project creation and deletion"
```

---

### Task 7: Remove technical codes from Resources, APUs, Budgets and History

**Files:**
- Modify: `frontend/src/shared/components/AppShell.tsx`
- Modify: `frontend/src/shared/components/PageHeader.tsx`
- Modify: `frontend/src/modules/resources/ResourcesPage.tsx`
- Modify: `frontend/src/modules/resources/PricesPanel.tsx`
- Modify: `frontend/src/modules/apus/ApusPage.tsx`
- Modify: `frontend/src/modules/apus/ApuLibraryToolbar.tsx`
- Modify: `frontend/src/modules/apus/ApuEditor.tsx`
- Modify: `frontend/src/modules/apus/ApuComponentsTable.tsx`
- Modify: `frontend/src/modules/budgets/BudgetsPage.tsx`
- Modify: `frontend/src/modules/budgets/BudgetEditor.tsx`
- Modify: `frontend/src/modules/budgets/CostSummary.tsx`
- Modify: `frontend/src/modules/budgets/AuditTimeline.tsx`
- Modify: `frontend/src/modules/audit/AuditPage.tsx`
- Modify: `frontend/tests/app.test.tsx`
- Modify: `frontend/tests/resources.test.tsx`
- Modify: `frontend/tests/apu-library.test.tsx`
- Modify: `frontend/tests/apu-editor.test.tsx`
- Modify: `frontend/tests/budget-editor.test.tsx`

**Interfaces:**
- Consumes: human labels, normalized types and existing status formatter.
- Produces: a UI with no technical codes/UUIDs/correlation IDs in normal views.

- [ ] **Step 1: Add failing absence and names-only tests**

Use seeded technical values and assert they are not rendered:

```tsx
for (const hidden of ["MAT-0001", "APU-0001", "PRES-0001", "PRJ-0001", "correlation-uuid"]) {
  expect(screen.queryByText(hidden, {exact: false})).not.toBeInTheDocument();
}
expect(screen.getByRole("option", {name: "Casa Bellavista"})).toBeInTheDocument();
expect(screen.getByPlaceholderText("Buscar por nombre")).toBeInTheDocument();
```

Assert the resource success message says `Recurso guardado` and not `código interno`; APU and budget headings use `entityLabel`; classification controls show full official names only.

- [ ] **Step 2: Run frontend unit tests and verify RED**

Run:

```powershell
npm.cmd test -- --run
```

Expected: failures point to current `code-cell`, `V<n>`, `R<n>`, UUID and correlation rendering.

- [ ] **Step 3: Replace every technical presentation**

Perform a bounded search before editing:

```powershell
rg -n "\.code|Código|V\{|R\{|correlation_id|entity_id|PRJ /|APU /|PRES /|RSC /" frontend/src
```

For each match, either remove it or replace it with a human label/name. Keep `.code` only in non-rendering compatibility/export data. Search placeholders become `Buscar por nombre`. The history table shows `Fecha`, `Usuario`, `Elemento`, `Acción`, `Detalle`; map internal actions through a fixed Spanish dictionary and omit UUID/correlation cells.

- [ ] **Step 4: Update resource price location selector**

Use the same catalog endpoints as Projects. Default new prices to the remembered canton without changing that preference unless a project is saved. Render location names from API joins.

- [ ] **Step 5: Run all frontend tests, lint and build**

Run:

```powershell
npm.cmd test -- --run
npm.cmd run lint
npm.cmd run build
```

Expected: all tests pass, lint exits 0 and Vite build succeeds.

- [ ] **Step 6: Commit**

```powershell
git add frontend/src frontend/tests
git commit -m "feat: remove technical identifiers from the UI"
```

---

### Task 8: Preserve importer/exporter compatibility and update E2E flow

**Files:**
- Modify: `backend/app/imports/reference_budget.py`
- Modify: `backend/app/apus/export.py`
- Modify: `backend/app/budgets/export.py`
- Modify: `backend/tests/test_reference_import.py`
- Modify: `backend/tests/test_apu_export.py`
- Modify: `backend/tests/test_export.py`
- Modify: `frontend/e2e/cost-flow.spec.ts`
- Modify: `README.md`

**Interfaces:**
- Consumes: internal codes, external references, normalized location/classification IDs and UI contracts from Tasks 1–7.
- Produces: unchanged monetary exports, repeatable imports, and a complete simple-user journey.

- [ ] **Step 1: Write failing compatibility and E2E assertions**

Backend assertions:

```python
assert imported_project.display_number == first_import_project.display_number
assert imported_budget.total_cents == 10_490_040
assert external_reference.external_id == original_excel_code
assert exported_sheet["B6"].value == imported_apu.name
```

Update Playwright to create a project without filling any code, select Gualaceo, create project APU/budget, delete the project and use API requests to assert owned records return 404 while a pre-existing general APU still returns 200.

- [ ] **Step 2: Run focused tests and verify RED**

Run:

```powershell
python -m pytest tests/test_reference_import.py tests/test_apu_export.py tests/test_export.py -q
npm.cmd run e2e
```

Expected: old text locations/codes and old E2E code inputs fail.

- [ ] **Step 3: Adapt import/export boundaries**

Resolve legacy Excel place names through the location repository, store original codes only in `ExternalReference`, and generate domain display numbers once. Keep spreadsheet-specific code columns inside exported files when traceability requires them; never feed those columns back into visible labels. Preserve all current formula-injection guards and cent reconciliation checks.

- [ ] **Step 4: Update README diagrams and user instructions**

Update the ER diagram with catalog tables and delete actions. Add a short section: “La aplicación genera los identificadores; el usuario solo escribe nombres y selecciona ubicaciones.” Document that project deletion preserves shared libraries.

- [ ] **Step 5: Run focused suites and commit**

Run:

```powershell
python -m pytest tests/test_reference_import.py tests/test_apu_export.py tests/test_export.py -q
npm.cmd run e2e
```

Expected: importer totals remain exact and Playwright passes the simplified journey.

```powershell
git add backend/app/imports backend/app/apus/export.py backend/app/budgets/export.py backend/tests frontend/e2e README.md
git commit -m "test: verify simple workflow and Excel isolation"
```

---

### Task 9: Full verification, Docker migration and browser acceptance

**Files:**
- Modify only if verification exposes a defect in files already listed above.

**Interfaces:**
- Consumes: complete implementation.
- Produces: evidence that migration, cascade deletion, calculations, UI and Docker runtime are healthy.

- [ ] **Step 1: Run the complete backend suite with coverage**

```powershell
python -m pytest -q --cov=app
```

Expected: zero failures and coverage at or above the existing 93% baseline.

- [ ] **Step 2: Run complete frontend verification**

```powershell
npm.cmd test -- --run
npm.cmd run lint
npm.cmd run build
```

Expected: zero failed tests, lint errors or TypeScript/build errors.

- [ ] **Step 3: Rebuild Docker and verify migration head**

```powershell
docker compose up -d --build --wait
docker compose exec backend python -m alembic current
docker compose ps
```

Expected: `0005 (head)` and db/backend/frontend all `healthy`.

- [ ] **Step 4: Run Playwright against the rebuilt containers**

```powershell
npm.cmd run e2e
```

Expected: all desktop workflow and mobile overflow tests pass.

- [ ] **Step 5: Inspect the visible app and console**

Open `http://localhost:5173/projects`, create one project, verify Cuenca default/last-canton behavior, inspect Projects, Resources, APUs, Budgets and History for technical codes, and confirm zero browser console errors. Keep the Projects tab open for the user.

- [ ] **Step 6: Check repository integrity and commit any verification-only fix**

```powershell
git status --short
git diff --check
git log -8 --oneline --decorate
```

Expected: clean worktree, no whitespace errors and one focused commit per task. If verification required a fix, repeat the failing command before committing it with `git commit -m "fix: resolve simple workflow verification findings"`.
