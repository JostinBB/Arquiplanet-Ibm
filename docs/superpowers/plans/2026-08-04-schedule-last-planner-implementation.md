# Schedule and Last Planner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate and control a construction schedule from selected published budget items, including CPM, baseline, progress, six-week planning, constraints and PPC.

**Architecture:** A new `schedules` module owns normalized calendars, activities, dependencies, baselines, progress and Last Planner records. Pure calculation functions receive immutable dataclasses/decimals; services validate ownership and persist results. React provides Gantt, Avance and Plan de 6 semanas tabs.

**Tech Stack:** FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, PostgreSQL/SQLite tests, React 19, TanStack Query, Vitest.

## Global Constraints

- Generate only from user-selected items of a published budget.
- Use `DATE`, integer working days, `NUMERIC(18,6)` and Python `Decimal`; never `float`.
- Missing productivity remains `Falta duración`; cost never invents productivity.
- Dependencies are normalized FKs and must remain acyclic.
- Baselines, progress history and locked weekly plans are immutable.
- Default locale is Cuenca, Azuay and timezone `America/Guayaquil`.

---

### Task 1: Add normalized schedule persistence

**Files:**
- Create: `backend/app/schedules/__init__.py`
- Create: `backend/app/schedules/models.py`
- Create: `backend/app/schedules/schemas.py`
- Create: `backend/migrations/versions/0007_schedule_last_planner.py`
- Create: `backend/tests/test_schedule_schema.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/tests/test_migrations.py`

**Interfaces:**
- Produces calendar, schedule, activity, allocation, dependency, baseline, progress, constraint, weekly plan and commitment models.
- Consumes `Budget`, `BudgetItem`, `Project` and existing exact type mixins.

- [ ] **Step 1: Write failing metadata tests**

```python
def test_schedule_schema_has_no_float_or_json_links():
    for name in SCHEDULE_TABLES:
        for column in Base.metadata.tables[name].c:
            assert not isinstance(column.type, Float)
    assert "predecessor_id" in Base.metadata.tables["schedule_dependencies"].c
    assert "successor_id" in Base.metadata.tables["schedule_dependencies"].c
    assert "dependencies" not in Base.metadata.tables["schedule_activities"].c
```

- [ ] **Step 2: Run and verify RED**

Run: `python -m pytest tests/test_schedule_schema.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: schedule tables do not exist.

- [ ] **Step 3: Define models and checks**

Create `work_calendars`, `work_calendar_weekdays`, `work_calendar_exceptions`, `schedules`, `schedule_activities`, `schedule_activity_budget_items`, `schedule_dependencies`, `schedule_baselines`, `schedule_baseline_activities`, `schedule_progress_entries`, `schedule_constraints`, `weekly_plans` and `weekly_commitments` exactly as the approved design. `schedules.budget_id` is unique and derives the project; do not duplicate `project_id`.

```python
class ScheduleDependency(Base, TimestampMixin):
    __tablename__ = "schedule_dependencies"
    __table_args__ = (
        CheckConstraint("dependency_type IN ('FS','SS','FF','SF')"),
        CheckConstraint("predecessor_id <> successor_id"),
        UniqueConstraint("predecessor_id", "successor_id", name="uq_schedule_dependency_pair"),
    )
```

- [ ] **Step 4: Add migration and upgrade/downgrade tests**

Run: `python -m pytest tests/test_schedule_schema.py tests/test_migrations.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: `0006 → 0007 → 0006` passes with all FK actions and checks.

- [ ] **Step 5: Commit**

```powershell
git add backend/app/schedules backend/app/core/models.py backend/migrations/versions/0007_schedule_last_planner.py backend/tests/test_schedule_schema.py backend/tests/test_migrations.py
git commit -m "feat: add normalized schedule and last planner schema"
```

---

### Task 2: Implement work calendar, duration and CPM calculator

**Files:**
- Create: `backend/app/schedules/calculator.py`
- Create: `backend/tests/test_schedule_calculator.py`

**Interfaces:**
- Produces `duration_days`, `add_working_days`, `validate_acyclic`, `calculate_cpm`, `calculate_ppc`.
- Consumes plain dataclasses, `date`, `Decimal` and integer days only.

- [ ] **Step 1: Write failing pure tests**

```python
def test_duration_ceil_and_missing_productivity():
    assert duration_days(Decimal("10"), Decimal("3"), 1) == 4
    assert duration_days(Decimal("10"), None, 1) is None

def test_calendar_skips_weekend_and_exception():
    calendar = CalendarSpec(working_weekdays={0,1,2,3,4}, exceptions={date(2026, 8, 10): False})
    assert add_working_days(date(2026, 8, 7), 2, calendar) == date(2026, 8, 12)

def test_cycle_is_rejected():
    with pytest.raises(ScheduleCycleError):
        validate_acyclic([edge("a", "b"), edge("b", "a")])
```

- [ ] **Step 2: Run and verify RED**

Run: `python -m pytest tests/test_schedule_calculator.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: missing calculator functions.

- [ ] **Step 3: Implement deterministic calculations**

```python
def duration_days(quantity: Decimal, daily_productivity: Decimal | None, crews: int) -> int | None:
    if daily_productivity is None:
        return None
    if quantity <= 0 or daily_productivity <= 0 or crews <= 0:
        raise ValueError("Cantidad, rendimiento y cuadrillas deben ser positivos.")
    return int((quantity / (daily_productivity * Decimal(crews))).to_integral_value(rounding=ROUND_CEILING))

def calculate_ppc(completed: int, not_completed: int) -> Decimal | None:
    denominator = completed + not_completed
    if denominator == 0:
        return None
    return (Decimal(100) * Decimal(completed) / Decimal(denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
```

Implement topological ordering, FS/SS/FF/SF forward/backward passes and zero-slack critical marking without external graph libraries.

- [ ] **Step 4: Run the full calculator matrix**

Run: `python -m pytest tests/test_schedule_calculator.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: duration, calendar, four dependency types, lags, critical path, cycles and PPC tests pass.

- [ ] **Step 5: Commit**

```powershell
git add backend/app/schedules/calculator.py backend/tests/test_schedule_calculator.py
git commit -m "feat: calculate exact construction schedules"
```

---

### Task 3: Generate schedules, baseline and record progress

**Files:**
- Create: `backend/app/schedules/repository.py`
- Create: `backend/app/schedules/service.py`
- Create: `backend/app/schedules/router.py`
- Create: `backend/tests/test_schedules.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Produces `/api/v1/work-calendars` and `/api/v1/schedules` routes through baseline/progress.
- Consumes persistence from Task 1 and calculations from Task 2.

- [ ] **Step 1: Write failing generation and immutability tests**

```python
def test_generates_only_selected_published_budget_items(client, published_budget):
    chosen = [published_budget.item_ids[1]]
    response = client.post("/api/v1/schedules/from-budget", json={
        "budget_id": published_budget.id, "budget_item_ids": chosen,
        "name": "Cronograma Casa Paccha", "start_date": "2026-08-10"
    })
    assert response.status_code == 201
    assert [link["budget_item_id"] for link in response.json()["activity_budget_items"]] == chosen

def test_baseline_is_immutable_after_activity_change(client, draft_schedule):
    baseline = client.post(f"/api/v1/schedules/{draft_schedule.id}/baselines", json={"name": "Contrato", "reason": "Aprobado"}).json()
    update_activity_duration(client, draft_schedule, 9)
    assert get_baseline(client, baseline["id"])["activities"][0]["duration_days"] != 9
```

- [ ] **Step 2: Run and verify RED**

Run: `python -m pytest tests/test_schedules.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: 404 routes.

- [ ] **Step 3: Implement service validation and routes**

Require a published budget, unique selected IDs belonging to it and a matching project calendar. One activity is created per selected item with normalized N:M allocation. Missing productivity sets `duration_source="missing"` and null duration. Recalculation rejects cycles before writing computed dates/slacks.

Baseline creation copies immutable activity values in one transaction. Progress creation requires nondecreasing accumulated quantity/percentage unless `supersedes_entry_id` points to the current entry; corrections remain append-only.

- [ ] **Step 4: Run API and audit tests**

Run: `python -m pytest tests/test_schedules.py tests/test_audit.py tests/test_budgets.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: generation, selection, dependencies, baseline, progress, ownership and audit cases pass.

- [ ] **Step 5: Commit**

```powershell
git add backend/app/schedules backend/app/main.py backend/tests/test_schedules.py backend/tests/test_audit.py
git commit -m "feat: generate and baseline project schedules"
```

---

### Task 4: Implement six-week planning, constraints and PPC

**Files:**
- Modify: `backend/app/schedules/schemas.py`
- Modify: `backend/app/schedules/repository.py`
- Modify: `backend/app/schedules/service.py`
- Modify: `backend/app/schedules/router.py`
- Create: `backend/tests/test_last_planner.py`

**Interfaces:**
- Produces constraints, weekly plans, commitments, locking and PPC routes from the approved design.
- Consumes `calculate_ppc` from Task 2 and activities from Task 3.

- [ ] **Step 1: Write failing Last Planner tests**

```python
def test_locked_plan_requires_reason_for_failure(client, weekly_plan):
    lock_plan(client, weekly_plan)
    response = client.patch(f"/api/v1/schedules/{weekly_plan.schedule_id}/commitments/{weekly_plan.commitment_id}",
        json={"status": "not_completed", "failure_reason": None})
    assert response.status_code == 422

def test_ppc_uses_completed_and_not_completed(client, weekly_plan):
    complete_commitments(client, weekly_plan, completed=3, not_completed=1)
    payload = client.get(f"/api/v1/schedules/{weekly_plan.schedule_id}/ppc").json()
    assert payload[0]["ppc_percent"] == "75.00"
```

- [ ] **Step 2: Run and verify RED**

Run: `python -m pytest tests/test_last_planner.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: missing routes.

- [ ] **Step 3: Implement state transitions**

Constraints move `open → released`; released requires `released_on`. Weekly plans cover a Monday and expose the following six weeks. A locked plan cannot add/remove commitments. A not-completed commitment requires a fixed Spanish reason category plus optional notes. PPC excludes draft/removed commitments and uses only locked plans.

- [ ] **Step 4: Run focused tests**

Run: `python -m pytest tests/test_last_planner.py tests/test_schedule_calculator.py -q --basetemp .test-tmp -p no:cacheprovider`

Expected: all Last Planner and PPC cases pass.

- [ ] **Step 5: Commit**

```powershell
git add backend/app/schedules backend/tests/test_last_planner.py
git commit -m "feat: add last planner commitments and ppc"
```

---

### Task 5: Add Cronograma UI with Gantt, progress and six-week plan

**Files:**
- Create: `frontend/src/modules/schedules/SchedulesPage.tsx`
- Create: `frontend/src/modules/schedules/GanttPanel.tsx`
- Create: `frontend/src/modules/schedules/ProgressPanel.tsx`
- Create: `frontend/src/modules/schedules/LastPlannerPanel.tsx`
- Create: `frontend/tests/schedules.test.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/shared/components/AppShell.tsx`
- Modify: `frontend/src/styles/global.css`

**Interfaces:**
- Produces `/schedules` labelled `Cronograma`.
- Consumes schedule, calendar, progress and Last Planner APIs.

- [ ] **Step 1: Write failing user-flow tests**

```tsx
it("genera actividades solo de partidas seleccionadas", async () => {
  renderSchedules();
  await user.selectOptions(screen.getByLabelText("Presupuesto publicado"), budgetId);
  await user.click(screen.getByRole("checkbox", {name: "Excavación manual"}));
  await user.click(screen.getByRole("button", {name: "Generar cronograma"}));
  expect(api.post).toHaveBeenCalledWith("/schedules/from-budget", expect.objectContaining({budget_item_ids: [itemId]}));
});

it("muestra falta de duración sin inventar días", async () => {
  renderSchedulesWithMissingProductivity();
  expect(await screen.findByText("Falta duración")).toBeInTheDocument();
  expect(screen.queryByText("1 día")).not.toBeInTheDocument();
});
```

- [ ] **Step 2: Run and verify RED**

Run: `npm.cmd test -- --run tests/schedules.test.tsx`

Expected: missing modules.

- [ ] **Step 3: Implement accessible tabs and table Gantt**

Gantt uses a sticky activity table plus CSS grid time cells; editing is through labelled fields rather than drag-only bars. Basic dependency defaults to FS; advanced details reveal SS/FF/SF and lag. Avance records accumulated quantity and displays baseline variance. Plan de 6 semanas shows constraints, commitments, causes and PPC.

- [ ] **Step 4: Verify UI and build**

Run:

```powershell
npm.cmd test -- --run tests/schedules.test.tsx tests/app.test.tsx
npm.cmd run build
```

Expected: interactions, accessible names and build pass.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/modules/schedules frontend/src/shared/types.ts frontend/src/app/App.tsx frontend/src/shared/components/AppShell.tsx frontend/src/styles/global.css frontend/tests/schedules.test.tsx frontend/tests/app.test.tsx
git commit -m "feat: add gantt progress and six week planning"
```

---

### Task 6: Verify schedule end to end

**Files:**
- Modify only previously listed files when verification exposes a defect.

**Interfaces:**
- Consumes Tasks 1–5.
- Produces regression evidence for dates, Decimal calculations, API and UI.

- [ ] **Step 1: Run the complete backend suite**

Run: `python -m pytest -q --basetemp .test-tmp -p no:cacheprovider`

Expected: zero failures.

- [ ] **Step 2: Run complete frontend verification**

Run: `npm.cmd test -- --run` then `npm.cmd run build`.

Expected: zero failures.

- [ ] **Step 3: Check migration head and repository integrity**

Run: `python -m alembic heads`, `git diff --check`, and `git status --short`.

Expected: one head at `0007`, no whitespace errors and no accidental files.
