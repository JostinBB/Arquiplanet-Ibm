# Execution and Analytics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir partes diarios, plan/base/real, costo real, curvas S y analítica explicable a Arquiplanet Costos con una interfaz rápida para obra.

**Architecture:** Mantener el monolito modular. `schedules` conserva el plan y pronóstico; `execution` registra hechos diarios y costos manuales; `inventory` valora materiales; `analytics` es lectura pura sobre esos dominios. Las rutas coordinan servicios, las transacciones quedan en servicios y los cálculos aceptan datos simples y devuelven `dataclass(frozen=True)`.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, pytest; React 19, TypeScript 5.8, TanStack Query, Vite, Vitest y Testing Library; Docker Compose.

## Global Constraints

- Implementar la especificación `docs/superpowers/specs/2026-08-08-execution-analytics-design.md` sin reducir su alcance.
- La migración nueva es `0008_execution_analytics` y depende únicamente de `0007`.
- Dinero: enteros en centavos, rango `0..9_007_199_254_740_991`, `ROUND_HALF_UP`.
- Cantidades, horas, rendimientos e índices: `Decimal`/`NUMERIC(18,6)`; la API intercambia decimales como texto; nunca `float`.
- Orden de locks: proyecto → cronograma → parte → bodegas/recursos relacionados.
- `analytics` no escribe modelos de `schedules`, `execution`, `inventory`, `budgets` ni `apus`.
- Partes publicados y líneas base son inmutables; una corrección añade historia enlazada.
- No añadir una librería de gráficos: usar SVG/HTML accesible y tabla equivalente.
- No mostrar UUID, códigos importados ni nombres de tabla al usuario.
- Mantener compatibilidad con `/schedules/{id}/progress` mediante el adaptador especificado.
- Toda acción destructiva u oficial exige confirmación; estados de carga usan `role="status"` y errores `role="alert"`.
- La vista móvil de 390 px no puede desbordar el documento horizontalmente.
- Cada tarea usa TDD rojo-verde-refactor y termina con un commit pequeño.

## File Map

### Backend nuevo

- `backend/app/execution/models.py`: partes, actividades y costos reales.
- `backend/app/execution/schemas.py`: contratos estrictos y serialización decimal.
- `backend/app/execution/repository.py`: consultas por lote y locks del libro diario.
- `backend/app/execution/calculator.py`: estado real efectivo y productividad observada.
- `backend/app/execution/service.py`: transacciones, publicación, corrección y auditoría.
- `backend/app/execution/router.py`: API `/daily-reports` y estado real.
- `backend/app/analytics/calculator.py`: EVM, curva S, pronósticos y alertas puros.
- `backend/app/analytics/schemas.py`: contratos de lectura.
- `backend/app/analytics/service.py`: reúne snapshots por fecha de corte.
- `backend/app/analytics/router.py`: API `/analytics`.
- `backend/migrations/versions/0008_execution_analytics.py`: tablas, FK, checks e índices.

### Backend modificado

- `backend/app/inventory/calculator.py`, `repository.py`, `service.py`: valoración promedio ponderada y congelamiento al publicar.
- `backend/app/schedules/models.py`, `schemas.py`, `calculator.py`, `repository.py`, `service.py`, `router.py`: calendario por actividad, estado real y forecast.
- `backend/app/core/models.py`: registrar modelos nuevos.
- `backend/app/main.py`: registrar routers.
- `backend/app/projects/service.py`: política de eliminación con partes oficiales.

### Frontend nuevo

- `frontend/src/modules/execution/ExecutionPage.tsx`: lista y flujo de partes.
- `frontend/src/modules/execution/DailyReportForm.tsx`: formulario guiado.
- `frontend/src/modules/execution/DailyReportSummary.tsx`: revisión/publicación/historial.
- `frontend/src/modules/schedules/ScheduleCalendar.tsx`: calendario mes/semana.
- `frontend/src/modules/analytics/AnalyticsPage.tsx`: tablero por obra/fecha.
- `frontend/src/modules/analytics/SCurveChart.tsx`: SVG + tabla.
- `frontend/src/modules/analytics/MetricCard.tsx`: KPI explicado.
- `frontend/src/modules/analytics/AlertsPanel.tsx`: alertas accionables.

### Frontend modificado

- `frontend/src/modules/schedules/SchedulesPage.tsx`, `GanttPanel.tsx`, `ProgressPanel.tsx`: vistas calendario y plan/base/real.
- `frontend/src/shared/types.ts`: contratos nuevos.
- `frontend/src/shared/components/AppShell.tsx`, `frontend/src/app/App.tsx`: navegación.
- `frontend/src/styles/global.css`: diseño responsive y accesible.

---

### Task 1: Valoración exacta de inventario

**Files:**
- Modify: `backend/app/inventory/calculator.py`
- Modify: `backend/app/inventory/repository.py`
- Modify: `backend/app/inventory/service.py`
- Test: `backend/tests/test_inventory.py`
- Test: `backend/tests/test_money.py`

**Interfaces:**
- Consumes: `InventoryMovement.quantity_delta`, `unit_cost_cents`, `total_cost_cents`; estados publicados `posted` y `reversed`.
- Produces: `weighted_average_unit_cost(session, warehouse_id, resource_id, *, exclude_document_id) -> int | None`; todo movimiento publicado queda valorado o la publicación falla con código estable.

- [ ] **Step 1: Escribir pruebas rojas de promedio, transferencia, consumo y reversión**

```python
def test_consumption_freezes_weighted_average_cost(client, inventory_seed):
    # 10 @ $1.00 + 10 @ $2.00 = promedio $1.50.
    for unit_cost in (100, 200):
        create_and_post(client, "receipt", [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "10.000000",
            "unit_cost_cents": unit_cost,
        }])
    consumption = create_and_post(
        client, "consumption", [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "-4.000000",
            "unit_cost_cents": None,
        }], project_id=inventory_seed.project_id,
    )
    line = consumption["movements"][0]
    assert line["unit_cost_cents"] == 150
    assert line["total_cost_cents"] == 600

def test_receipt_without_cost_is_rejected(client, inventory_seed):
    document = create_document(client, "receipt", [{
        "warehouse_id": inventory_seed.site_id,
        "resource_id": inventory_seed.material_id,
        "quantity_delta": "1.000000",
        "unit_cost_cents": None,
    }])
    response = client.post(f"/api/v1/inventory/documents/{document['id']}/post")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVENTORY_COST_REQUIRED"

def test_reversal_copies_frozen_cost(client, inventory_seed):
    create_and_post(client, "receipt", [{
        "warehouse_id": inventory_seed.site_id,
        "resource_id": inventory_seed.material_id,
        "quantity_delta": "10.000000",
        "unit_cost_cents": 150,
    }])
    original = create_and_post(client, "consumption", [{
        "warehouse_id": inventory_seed.site_id,
        "resource_id": inventory_seed.material_id,
        "quantity_delta": "-4.000000",
        "unit_cost_cents": None,
    }], project_id=inventory_seed.project_id)
    reversal = client.post(
        f"/api/v1/inventory/documents/{original['id']}/reverse",
        json={"reason": "Corrección"},
    ).json()
    assert reversal["movements"][0]["unit_cost_cents"] == original["movements"][0]["unit_cost_cents"]
    assert reversal["movements"][0]["total_cost_cents"] == original["movements"][0]["total_cost_cents"]
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_inventory.py -k "weighted_average or cost_required or frozen_cost"`

Expected: FAIL porque el consumo conserva `unit_cost_cents=None` y una recepción sin costo se publica.

- [ ] **Step 3: Implementar cálculo puro y consulta firmada**

```python
def weighted_average_cents(rows: Iterable[tuple[Decimal, int]]) -> int | None:
    quantity = Decimal("0")
    value = Decimal("0")
    for delta, unit_cost_cents in rows:
        quantity += delta
        value += delta * Decimal(unit_cost_cents)
    if quantity <= 0:
        return None
    return round_cents(value / quantity)

def weighted_average_unit_cost(
    session: Session,
    warehouse_id: UUID,
    resource_id: UUID,
    *,
    exclude_document_id: UUID,
) -> int | None:
    rows = session.execute(
        select(InventoryMovement.quantity_delta, InventoryMovement.unit_cost_cents)
        .join(InventoryDocument)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.warehouse_id == warehouse_id,
            InventoryMovement.resource_id == resource_id,
            InventoryMovement.document_id != exclude_document_id,
            InventoryMovement.unit_cost_cents.is_not(None),
        )
    )
    return weighted_average_cents(rows)
```

En `_post_document`, exigir costo para entradas; para cada salida sin costo, bloquear bodega/recurso, obtener promedio y congelar `unit_cost_cents` y `total_cost_cents`. En transferencias, copiar el mismo costo a entrada y salida. Si no existe costo, lanzar `INVENTORY_COST_UNAVAILABLE`.

- [ ] **Step 4: Ejecutar verde y regresión de dinero**

Run (workdir `backend`): `python -m pytest -q tests/test_inventory.py tests/test_money.py`

Expected: PASS, sin `float`, sin desbordamiento de centavos.

- [ ] **Step 5: Commit**

```bash
git add backend/app/inventory backend/tests/test_inventory.py backend/tests/test_money.py
git commit -m "feat: value published inventory movements"
```

### Task 2: Esquema normalizado de ejecución y calendario por actividad

**Files:**
- Create: `backend/app/execution/__init__.py`
- Create: `backend/app/execution/models.py`
- Create: `backend/app/execution/schemas.py`
- Create: `backend/migrations/versions/0008_execution_analytics.py`
- Modify: `backend/app/schedules/models.py`
- Modify: `backend/app/schedules/schemas.py`
- Modify: `backend/app/core/models.py`
- Test: `backend/tests/test_execution_schema.py`
- Test: `backend/tests/test_migrations.py`
- Test: `backend/tests/test_schema.py`

**Interfaces:**
- Consumes: `Project`, `Schedule`, `ScheduleActivity`, `BudgetItem`, `WorkCalendar`.
- Produces: `DailyReport`, `DailyActivityEntry`, `ExecutionCostEntry`; `ActivityCreate/Update.work_calendar_id`.

- [ ] **Step 1: Escribir pruebas rojas de metadata y contratos estrictos**

```python
def fk_target(table, column_name: str) -> str:
    foreign_key = next(iter(table.c[column_name].foreign_keys))
    return foreign_key.target_fullname

def test_execution_schema_has_expected_foreign_keys():
    report = Base.metadata.tables["daily_reports"]
    entry = Base.metadata.tables["daily_activity_entries"]
    cost = Base.metadata.tables["execution_cost_entries"]
    assert fk_target(report, "project_id") == "projects.id"
    assert fk_target(report, "schedule_id") == "schedules.id"
    assert fk_target(entry, "activity_id") == "schedule_activities.id"
    assert fk_target(cost, "budget_item_id") == "budget_items.id"

def test_daily_report_rejects_numeric_json_for_decimals():
    with pytest.raises(ValidationError):
        DailyReportCreate(
            project_id=uuid4(), schedule_id=uuid4(), report_date=date.today(),
            responsible="Residente", weather="despejado", working_hours=8,
            activities=[], costs=[], general_notes="Inspección sin producción",
        )
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_execution_schema.py tests/test_migrations.py -k "execution or 0008"`

Expected: ERROR de importación `app.execution` y ausencia de revisión `0008`.

- [ ] **Step 3: Crear modelos, schemas y migración**

```python
class DailyReport(Base, TimestampMixin, VersionMixin):
    __tablename__ = "daily_reports"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), index=True)
    schedule_id: Mapped[UUID] = mapped_column(ForeignKey("schedules.id", ondelete="RESTRICT"), index=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    responsible: Mapped[str] = mapped_column(String(255))
    weather: Mapped[str] = mapped_column(String(20))
    working_hours: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    general_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    corrects_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("daily_reports.id", ondelete="RESTRICT"), unique=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
```

Crear checks exactamente para catálogos, cantidades, horas, estados y costos del spec. Añadir `schedule_activities.work_calendar_id` con FK `work_calendars.id ON DELETE RESTRICT`. Registrar `execution_models` en `core.models`. Serializar todos los `Decimal` con seis posiciones.

- [ ] **Step 4: Verificar migración y schemas**

Run (workdir `backend`): `python -m pytest -q tests/test_execution_schema.py tests/test_migrations.py tests/test_schema.py`

Expected: PASS y `python -m alembic heads` devuelve `0008 (head)`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/execution backend/app/schedules/models.py backend/app/schedules/schemas.py backend/app/core/models.py backend/migrations/versions/0008_execution_analytics.py backend/tests/test_execution_schema.py backend/tests/test_migrations.py backend/tests/test_schema.py
git commit -m "feat: add normalized daily execution schema"
```

### Task 3: Libro diario, publicación y corrección

**Files:**
- Create: `backend/app/execution/calculator.py`
- Create: `backend/app/execution/repository.py`
- Create: `backend/app/execution/service.py`
- Create: `backend/app/execution/router.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/projects/service.py`
- Test: `backend/tests/test_execution.py`
- Test: `backend/tests/test_lock_queries.py`
- Test: `backend/tests/test_project_deletion.py`

**Interfaces:**
- Consumes: Task 2 models/schemas; project/schedule repository locks; `write_audit_event`.
- Produces: API `/api/v1/daily-reports`; `ActivityActualState`; consulta efectiva por lote; partes oficiales protegidos.

**Test support:** En `test_execution.py`, crear `PlannedProjectSeed` con IDs de proyecto, cronograma, actividad y partida. La fixture `planned_project` debe construir esos registros mediante la API, reutilizando el patrón de `tests/test_schedules.py`. El payload será explícito y estable:

```python
@dataclass(frozen=True)
class PlannedProjectSeed:
    project_id: str
    schedule_id: str
    activity_id: str
    budget_item_id: str

def daily_payload(seed: PlannedProjectSeed) -> dict[str, object]:
    return {
        "project_id": seed.project_id,
        "schedule_id": seed.schedule_id,
        "report_date": "2026-08-08",
        "responsible": "Arq. Jostin",
        "weather": "clear",
        "working_hours": "8.000000",
        "general_notes": "Jornada normal",
        "activities": [{
            "activity_id": seed.activity_id,
            "executed_quantity": "2.000000",
            "crew_count": "4.000000",
            "hours_worked": "8.000000",
            "remaining_duration_days": 2,
            "status": "in_progress",
        }],
        "costs": [],
    }
```

- [ ] **Step 1: Escribir pruebas rojas del ciclo de vida**

```python
def test_daily_report_is_atomic_and_published_is_immutable(client, planned_project):
    created = client.post("/api/v1/daily-reports", json=daily_payload(planned_project)).json()
    assert created["status"] == "draft"
    published = client.post(f"/api/v1/daily-reports/{created['id']}/publish").json()
    assert published["status"] == "published"
    response = client.patch(
        f"/api/v1/daily-reports/{created['id']}",
        json={"row_version": published["row_version"], "responsible": "Otro"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DAILY_REPORT_IMMUTABLE"

def test_correction_replaces_but_preserves_original(client, published_report):
    correction = client.post(
        f"/api/v1/daily-reports/{published_report['id']}/correct",
        json={"reason": "Cantidad digitada incorrectamente"},
    ).json()
    assert correction["status"] == "draft"
    assert correction["corrects_report_id"] == published_report["id"]
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_execution.py tests/test_lock_queries.py -k "daily_report or execution"`

Expected: 404 para `/api/v1/daily-reports`.

- [ ] **Step 3: Implementar repositorio, estado efectivo y servicio**

```python
@dataclass(frozen=True, slots=True)
class ActivityActualState:
    activity_id: UUID
    actual_start: date | None
    actual_finish: date | None
    cumulative_quantity: Decimal
    remaining_duration_days: int | None
    observed_productivity: Decimal | None
    status: Literal["not_started", "in_progress", "suspended", "completed"]

def effective_reports(reports: Iterable[DailyReport]) -> list[DailyReport]:
    corrected_ids = {
        report.corrects_report_id
        for report in reports
        if report.status == "published" and report.corrects_report_id is not None
    }
    return [
        report for report in reports
        if report.status == "published" and report.id not in corrected_ids
    ]
```

Crear el parte y sus hijos en una transacción. Antes de publicar: bloquear proyecto → cronograma → parte, validar pertenencia/fecha/calendario/costos, cambiar a `published`, marcar el origen como `corrected` si aplica y auditar. Eliminar solo borradores. Listar con filtros y paginación (`limit=50`, máximo 100).

- [ ] **Step 4: Conectar router y política de borrado; ejecutar verde**

Run (workdir `backend`): `python -m pytest -q tests/test_execution.py tests/test_lock_queries.py tests/test_project_deletion.py`

Expected: PASS; proyecto con parte publicado devuelve `PROJECT_HAS_OFFICIAL_EXECUTION`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/execution backend/app/main.py backend/app/projects/service.py backend/tests/test_execution.py backend/tests/test_lock_queries.py backend/tests/test_project_deletion.py
git commit -m "feat: publish auditable daily field reports"
```

### Task 4: Forecast con progreso real y calendarios por actividad

**Files:**
- Modify: `backend/app/schedules/calculator.py`
- Modify: `backend/app/schedules/repository.py`
- Modify: `backend/app/schedules/service.py`
- Modify: `backend/app/schedules/router.py`
- Modify: `backend/app/schedules/schemas.py`
- Modify: `backend/app/execution/service.py`
- Test: `backend/tests/test_schedule_forecast.py`
- Test: `backend/tests/test_schedules.py`

**Interfaces:**
- Consumes: `ActivityActualState`, `CalendarSpec`, dependencias existentes.
- Produces: `ForecastActivityResult`, `ForecastResult`; GET estado real y POST forecast; adapter de progreso legado.

- [ ] **Step 1: Escribir pruebas rojas de forecast**

```python
def test_forecast_freezes_actuals_and_reschedules_remaining_work():
    result = calculate_forecast(
        activities=[
            ForecastActivitySpec("done", 5, actual_start=date(2026, 8, 3), actual_finish=date(2026, 8, 7)),
            ForecastActivitySpec("active", 4, actual_start=date(2026, 8, 10), remaining_duration_days=2),
            ForecastActivitySpec("future", 3),
        ],
        dependencies=[DependencySpec("done", "active"), DependencySpec("active", "future")],
        status_date=date(2026, 8, 11),
        default_calendar=CalendarSpec(
            working_weekdays=frozenset({0, 1, 2, 3, 4}),
            exceptions={},
        ),
        calendars_by_activity={},
    )
    assert result.activities["done"].forecast_finish == date(2026, 8, 7)
    assert result.activities["active"].forecast_finish == date(2026, 8, 13)
    assert result.activities["future"].forecast_start == date(2026, 8, 14)
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_schedule_forecast.py`

Expected: ERROR de importación `ForecastActivitySpec`.

- [ ] **Step 3: Implementar valores y algoritmo determinista**

```python
@dataclass(frozen=True, slots=True)
class ForecastActivitySpec:
    activity_id: Hashable
    planned_duration_days: int
    actual_start: date | None = None
    actual_finish: date | None = None
    remaining_duration_days: int | None = None
    status: str = "not_started"

@dataclass(frozen=True, slots=True)
class ForecastActivityResult:
    activity_id: Hashable
    actual_start: date | None
    actual_finish: date | None
    forecast_start: date | None
    forecast_finish: date | None
    remaining_duration_days: int
    calendar_source: str
    warning_codes: tuple[str, ...]
```

Reutilizar orden topológico; completed usa fechas reales, in-progress comienza trabajo restante después de `status_date`, future respeta predecesoras. Resolver calendario por actividad con fallback al cronograma. No alterar hechos incompatibles: añadir `ACTUAL_LOGIC_CONFLICT`.

- [ ] **Step 4: Exponer API y adaptar progreso legado**

`GET /schedules/{id}/actual-state?status_date=` devuelve estados por lote. `POST /schedules/{id}/forecast` valida línea base/fecha, calcula y guarda únicamente fechas de pronóstico mutables. `/progress` calcula delta y crea parte mínimo mediante `execution.service`.

Run (workdir `backend`): `python -m pytest -q tests/test_schedule_forecast.py tests/test_schedules.py tests/test_execution.py`

Expected: PASS para forecast, override de calendario y compatibilidad.

- [ ] **Step 5: Commit**

```bash
git add backend/app/schedules backend/app/execution/service.py backend/tests/test_schedule_forecast.py backend/tests/test_schedules.py backend/tests/test_execution.py
git commit -m "feat: forecast schedules from actual field progress"
```

### Task 5: Calculador puro de analítica

**Files:**
- Create: `backend/app/analytics/__init__.py`
- Create: `backend/app/analytics/calculator.py`
- Test: `backend/tests/test_analytics_calculator.py`
- Test: `backend/tests/test_money.py`

**Interfaces:**
- Consumes: puntos planificados, cantidades físicas, costos reales, forecast y reglas versionadas.
- Produces: `EarnedValueSnapshot`, `CurvePoint`, `ForecastResult`, `AnalyticsAlert`; funciones exactas sin ORM.

- [ ] **Step 1: Escribir pruebas rojas de EVM, curvas y alertas**

```python
def test_earned_value_is_exact_and_caps_scope_at_one_hundred_percent():
    snapshot = earned_value(
        bac_cents=100_000,
        planned_value_cents=50_000,
        earned_value_cents=60_000,
        actual_cost_cents=75_000,
    )
    assert snapshot.sv_cents == 10_000
    assert snapshot.cv_cents == -15_000
    assert snapshot.spi == Decimal("1.200000")
    assert snapshot.cpi == Decimal("0.800000")
    assert snapshot.eac_cents == 125_000

def test_empty_denominators_are_none_not_zero():
    snapshot = earned_value(100_000, 0, 0, 0)
    assert snapshot.spi is None
    assert snapshot.cpi is None
    assert snapshot.eac_cents is None

def test_low_productivity_alert_requires_three_observations():
    assert productivity_alert(Decimal("10"), [Decimal("7"), Decimal("7")]) is None
    assert productivity_alert(Decimal("10"), [Decimal("7"), Decimal("8"), Decimal("7")]).code == "LOW_PRODUCTIVITY"
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_analytics_calculator.py`

Expected: ERROR de importación `app.analytics`.

- [ ] **Step 3: Implementar valores y fórmulas**

```python
FORMULA_VERSION = "1.0"

@dataclass(frozen=True, slots=True)
class EarnedValueSnapshot:
    bac_cents: int
    pv_cents: int
    ev_cents: int
    ac_cents: int
    sv_cents: int
    cv_cents: int
    spi: Decimal | None
    cpi: Decimal | None
    etc_cents: int | None
    eac_cents: int | None

def safe_index(numerator: int, denominator: int) -> Decimal | None:
    if denominator <= 0:
        return None
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.000001"), rounding=ROUND_HALF_UP
    )
```

Implementar BAC por asignación, distribución por días laborables, EV limitado por cantidad, AC firmado, curva diaria/semanal, mediana de últimos cinco positivos y alertas con umbrales centralizados.

- [ ] **Step 4: Ejecutar verde y propiedades de rango**

Run (workdir `backend`): `python -m pytest -q tests/test_analytics_calculator.py tests/test_money.py`

Expected: PASS; ningún resultado supera `MAX_SAFE_CENTS` ni usa `float`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/analytics backend/tests/test_analytics_calculator.py backend/tests/test_money.py
git commit -m "feat: calculate explainable construction analytics"
```

### Task 6: Servicio y API de analítica por fecha de corte

**Files:**
- Create: `backend/app/analytics/schemas.py`
- Create: `backend/app/analytics/service.py`
- Create: `backend/app/analytics/router.py`
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_architecture.py`
- Test: `backend/tests/test_analytics.py`

**Interfaces:**
- Consumes: Task 5 calculator; queries batch de presupuestos, líneas base, partes e inventario.
- Produces: endpoints overview, S-curve, productivity, alerts y compare; `formula_version="1.0"` y warnings estructurados.

**Test support:** En `test_analytics.py`, la fixture `analytical_project` construye con las APIs públicas un proyecto con presupuesto publicado, cronograma, línea base, recepción/consumo publicado y parte diario publicado. Devuelve un valor inmutable con `id`, `schedule_id` y `baseline_id`; fija fecha y valores para que PV sea 50 000 y AC 45 000 centavos.

- [ ] **Step 1: Escribir pruebas rojas de API y frontera read-only**

```python
def test_overview_combines_plan_execution_and_inventory(client, analytical_project):
    response = client.get(
        f"/api/v1/analytics/projects/{analytical_project.id}/overview",
        params={"status_date": "2026-08-14"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["formula_version"] == "1.0"
    assert body["earned_value"]["pv_cents"] == 50_000
    assert body["earned_value"]["ac_cents"] == 45_000

def test_analytics_module_cannot_mutate_domain_models():
    tree = ast.parse(Path("app/analytics/service.py").read_text(encoding="utf-8"))
    forbidden = {"add", "delete", "commit", "flush"}
    called_methods = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert called_methods.isdisjoint(forbidden)
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `backend`): `python -m pytest -q tests/test_analytics.py tests/test_architecture.py -k analytics`

Expected: 404 y ausencia del módulo router.

- [ ] **Step 3: Implementar consultas por lote y schemas**

```python
class AnalyticsEnvelope(StrictSchema):
    project_id: UUID
    schedule_id: UUID
    baseline_id: UUID | None
    status_date: date
    formula_version: Literal["1.0"]
    calculated_at: datetime
    warnings: list[AnalyticsWarningRead]

class OverviewRead(AnalyticsEnvelope):
    earned_value: EarnedValueRead
    forecast: ForecastRead
    physical_percent: Decimal
    ppc_percent: Decimal | None
    alerts: list[AnalyticsAlertRead]
```

Abrir una transacción de lectura, validar proyecto/cronograma/línea base, cargar todo por conjuntos de IDs y llamar funciones puras. Si no hay línea base, devolver métricas reales más `BASELINE_REQUIRED_FOR_PLANNED_VALUE`.

- [ ] **Step 4: Registrar router y ejecutar verde**

Run (workdir `backend`): `python -m pytest -q tests/test_analytics.py tests/test_architecture.py tests/test_schedules.py tests/test_inventory.py`

Expected: PASS; conteo de consultas constante al crecer actividades.

- [ ] **Step 5: Commit**

```bash
git add backend/app/analytics backend/app/main.py backend/tests/test_analytics.py backend/tests/test_architecture.py
git commit -m "feat: expose read-only project analytics"
```

### Task 7: Interfaz guiada de partes diarios

**Files:**
- Create: `frontend/src/modules/execution/ExecutionPage.tsx`
- Create: `frontend/src/modules/execution/DailyReportForm.tsx`
- Create: `frontend/src/modules/execution/DailyReportSummary.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/shared/components/AppShell.tsx`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/execution.test.tsx`
- Test: `frontend/tests/app.test.tsx`

**Interfaces:**
- Consumes: API Task 3, proyectos, cronogramas y partidas.
- Produces: ruta `/execution`, flujo de cinco pasos, borrador/publicación/corrección y ayuda contextual.

**Test support:** En `execution.test.tsx`, `renderExecution()` monta `MemoryRouter`, `QueryClientProvider` y la ruta `/execution`, con un adaptador `api` que responde proyectos, cronogramas, actividades y partes. `completeDailyReport(user)` selecciona obra, abre “Nuevo parte”, confirma la actividad propuesta y completa cantidad/cuadrilla/horas. Reiniciar `localStorage` y mocks en `beforeEach`.

- [ ] **Step 1: Escribir pruebas rojas del flujo rápido**

```tsx
it("propone hoy, responsable anterior y actividades programadas", async () => {
  renderExecution();
  await user.selectOptions(screen.getByLabelText(/obra/i), "project-1");
  await user.click(screen.getByRole("button", { name: /nuevo parte/i }));
  expect(screen.getByLabelText(/fecha/i)).toHaveValue("2026-08-08");
  expect(screen.getByLabelText(/responsable/i)).toHaveValue("Arq. Jostin");
  expect(screen.getByRole("checkbox", { name: /Hormigón simple/i })).toBeChecked();
});

it("publica solo después del resumen y confirmación", async () => {
  renderExecution();
  await completeDailyReport(user);
  expect(api.post).not.toHaveBeenCalledWith(expect.stringMatching(/publish/), expect.anything());
  await user.click(screen.getByRole("button", { name: /revisar parte/i }));
  await user.click(screen.getByRole("button", { name: /publicar parte/i }));
  expect(await screen.findByText(/Parte publicado/i)).toBeInTheDocument();
});
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `frontend`): `npm.cmd test -- --run tests/execution.test.tsx tests/app.test.tsx`

Expected: ERROR de importación `ExecutionPage`.

- [ ] **Step 3: Implementar navegación y formulario**

Crear queries por obra, parte y cronograma; recordar `arquiplanet.execution.project` y responsable. Usar un solo `<form>` con secciones numeradas, resumen antes de publicar y `Feedback`. En móvil, una columna; costos se ocultan hasta “Añadir costo”. El selector de material no existe.

```tsx
const steps = ["Datos del día", "Trabajo ejecutado", "Costos adicionales", "Revisión"] as const;

<PageHeader
  index="07"
  title="Ejecución"
  description="Registra lo ocurrido hoy; el sistema compara automáticamente con el plan."
/>
```

- [ ] **Step 4: Ejecutar verde, build y lint focal**

Run (workdir `frontend`): `npm.cmd test -- --run tests/execution.test.tsx tests/app.test.tsx`

Run (workdir `frontend`): `npm.cmd run build`

Run (workdir `frontend`): `npm.cmd run lint`

Expected: PASS; ruta y navegación accesibles.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/execution frontend/src/shared/types.ts frontend/src/app/App.tsx frontend/src/shared/components/AppShell.tsx frontend/src/styles/global.css frontend/tests/execution.test.tsx frontend/tests/app.test.tsx
git commit -m "feat: add guided daily field reports"
```

### Task 8: Calendario y Gantt plan/base/real

**Files:**
- Create: `frontend/src/modules/schedules/ScheduleCalendar.tsx`
- Modify: `frontend/src/modules/schedules/SchedulesPage.tsx`
- Modify: `frontend/src/modules/schedules/GanttPanel.tsx`
- Modify: `frontend/src/modules/schedules/ProgressPanel.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/schedules.test.tsx`

**Interfaces:**
- Consumes: Task 4 actual-state/forecast, calendarios y Task 7 enlace a parte.
- Produces: vistas calendario mensual/semanal y Gantt con base, forecast, real, fecha de corte.

**Test support:** Extender el helper existente `renderSchedules` como `renderScheduleTracking()`: montar `/schedules`, simular baseline, actual-state y forecast, e inyectar `mockNavigate` para comprobar el enlace al parte sin depender del navegador real.

- [ ] **Step 1: Escribir pruebas rojas visuales-semánticas**

```tsx
it("muestra línea base, pronóstico y real con texto además de color", async () => {
  renderScheduleTracking();
  await user.click(screen.getByRole("button", { name: /Gantt/i }));
  const activity = screen.getByRole("row", { name: /Hormigón simple/i });
  expect(within(activity).getByText(/Base: 10 al 12/)).toBeInTheDocument();
  expect(within(activity).getByText(/Pronóstico: 10 al 14/)).toBeInTheDocument();
  expect(within(activity).getByText(/Real: inició 11/)).toBeInTheDocument();
});

it("abre nuevo parte desde el día del calendario", async () => {
  renderScheduleTracking();
  await user.click(screen.getByRole("button", { name: /Calendario/i }));
  await user.click(screen.getByRole("button", { name: /14 agosto, 2 actividades/i }));
  expect(mockNavigate).toHaveBeenCalledWith("/execution?project=project-1&date=2026-08-14");
});
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `frontend`): `npm.cmd test -- --run tests/schedules.test.tsx -t "línea base|nuevo parte"`

Expected: no existe botón `Calendario` ni las tres capas.

- [ ] **Step 3: Implementar componentes y fecha de corte**

Crear matriz civil de mes/semana sin librería; cada celda lista actividades con etiquetas `Plan`, `Real`, `No laborable`. Gantt renderiza tres barras por actividad y una línea `aria-label="Fecha de corte …"`. La tabla contiene fechas equivalentes. Recalcular forecast exige confirmación y conserva hechos reales.

- [ ] **Step 4: Ejecutar verde y regresión completa de cronograma**

Run (workdir `frontend`): `npm.cmd test -- --run tests/schedules.test.tsx tests/execution.test.tsx`

Expected: PASS; sin estados falsos mientras cargan actuals/forecast.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/schedules frontend/src/shared/types.ts frontend/src/styles/global.css frontend/tests/schedules.test.tsx
git commit -m "feat: compare baseline forecast and actual calendar"
```

### Task 9: Tablero analítico explicable

**Files:**
- Create: `frontend/src/modules/analytics/AnalyticsPage.tsx`
- Create: `frontend/src/modules/analytics/SCurveChart.tsx`
- Create: `frontend/src/modules/analytics/MetricCard.tsx`
- Create: `frontend/src/modules/analytics/AlertsPanel.tsx`
- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/shared/components/AppShell.tsx`
- Modify: `frontend/src/styles/global.css`
- Test: `frontend/tests/analytics.test.tsx`
- Test: `frontend/tests/app.test.tsx`

**Interfaces:**
- Consumes: API Task 6.
- Produces: ruta `/analytics`, resumen, KPI, curva S accesible, alertas y explicación de registros.

**Test support:** En `analytics.test.tsx`, `renderAnalytics(overrides?)` monta `MemoryRouter` y `QueryClientProvider`, responde overview/curve/productivity/alerts con fechas fijas y mezcla `overrides` únicamente sobre `earned_value`. Mantener los valores monetarios como enteros y los índices/decimales como strings.

- [ ] **Step 1: Escribir pruebas rojas de lenguaje sencillo y N/D**

```tsx
it("explica KPI y conserva null como información insuficiente", async () => {
  renderAnalytics({ spi: null, cpi: "0.850000", eac_cents: 125000 });
  expect(await screen.findByText("Aún no hay datos suficientes")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /Cómo se calcula la eficiencia de costo/i }));
  expect(screen.getByText(/valor ganado dividido para costo real/i)).toBeInTheDocument();
});

it("la curva S tiene tabla equivalente", async () => {
  renderAnalytics();
  expect(await screen.findByRole("img", { name: /Curva S/i })).toBeInTheDocument();
  expect(screen.getByRole("table", { name: /Datos de curva S/i })).toBeInTheDocument();
});
```

- [ ] **Step 2: Ejecutar rojo**

Run (workdir `frontend`): `npm.cmd test -- --run tests/analytics.test.tsx tests/app.test.tsx`

Expected: ERROR de importación `AnalyticsPage`.

- [ ] **Step 3: Implementar dashboard sin dependencia gráfica**

```tsx
<MetricCard
  label="Eficiencia de costo"
  acronym="CPI"
  value={overview.earned_value.cpi}
  explanation="Valor ganado dividido para costo real. Menos de 1 indica que cuesta más producir el avance logrado."
  recordsHref={`/execution?project=${projectId}&through=${statusDate}`}
/>
```

`SCurveChart` calcula coordenadas desde strings/BigInt solo para escala visual; no altera los valores oficiales. Añadir `<table>` con centavos formateados. Alertas se ordenan `critical`, `warning`, `info` y enlazan actividad/parte.

- [ ] **Step 4: Ejecutar verde, build y lint**

Run (workdir `frontend`): `npm.cmd test -- --run tests/analytics.test.tsx tests/app.test.tsx`

Run (workdir `frontend`): `npm.cmd run build`

Run (workdir `frontend`): `npm.cmd run lint`

Expected: PASS; no aparece `NaN`, `Infinity` ni cero inventado.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/modules/analytics frontend/src/shared/types.ts frontend/src/app/App.tsx frontend/src/shared/components/AppShell.tsx frontend/src/styles/global.css frontend/tests/analytics.test.tsx frontend/tests/app.test.tsx
git commit -m "feat: add explainable construction analytics dashboard"
```

### Task 10: README, ayuda, integración y verificación final

**Files:**
- Modify: `README.md`
- Modify: `THIRD_PARTY_NOTICES.md` only if a new external implementation reference was actually used.
- Modify: `backend/tests/test_docker_compose.py`
- Test: all backend/frontend tests.

**Interfaces:**
- Consumes: Tasks 1–9 complete.
- Produces: documentación fiel, demo Docker `0008`, caso de aceptación verificado y rama limpia.

- [ ] **Step 1: Escribir pruebas/document checks rojos**

```python
def test_compose_backend_exposes_execution_and_analytics_modules():
    main = Path("app/main.py").read_text(encoding="utf-8")
    assert "execution_router" in main
    assert "analytics_router" in main

def test_readme_documents_plan_forecast_actual_and_evm():
    readme = Path("../README.md").read_text(encoding="utf-8")
    for phrase in ("Planificar → Ejecutar → Medir → Aprender", "Curva S", "SPI", "CPI", "Parte diario"):
        assert phrase in readme
```

- [ ] **Step 2: Ejecutar rojo antes de editar README**

Run (workdir `backend`): `python -m pytest -q tests/test_docker_compose.py -k "execution or readme"`

Expected: FAIL por documentación todavía ausente.

- [ ] **Step 3: Actualizar README con guía y diagramas reales**

Añadir exactamente:

- flujo de cuatro pasos y ejemplo semanal;
- árbol de módulos;
- fórmulas LaTeX de productividad, PV/EV/AC/SPI/CPI/EAC;
- ER de ejecución;
- clases de calculadores/valores;
- casos de uso;
- secuencias publicar parte → forecast y consumo → AC → analytics;
- leyenda plan/base/real;
- guía de pantallas, estados `N/D` y solución de errores frecuentes;
- alcance estadístico actual y condiciones de ML futuro.

- [ ] **Step 4: Ejecutar suites completas y migraciones**

Run (workdir `backend`): `python -m pytest -q --basetemp .test-tmp-final -p no:cacheprovider`

Expected: 0 fallos.

Run (workdir `backend`): `python -m alembic heads`

Expected: `0008 (head)`.

Run (workdir `frontend`): `npm.cmd test -- --run`

Run (workdir `frontend`): `npm.cmd run build`

Run (workdir `frontend`): `npm.cmd run lint`

Expected: 0 fallos, build y lint exit 0.

Run: `git diff --check`

Expected: sin errores de whitespace.

- [ ] **Step 5: Reconstruir Docker y verificar PostgreSQL**

Run: `docker compose up -d --build`

Expected: `db`, `backend` y `frontend` healthy.

Run: `docker compose exec -T backend alembic current`

Expected: `0008 (head)`.

Run: `Invoke-RestMethod http://localhost:8000/health`

Expected: `status=ok`.

- [ ] **Step 6: Verificación visual del caso de aceptación**

Abrir `http://localhost:5173` en el navegador integrado y completar los diez pasos de aceptación de la especificación. Verificar consola sin errores, navegación con teclado, ayudas contextuales, escritorio y viewport 390 × 844. Conservar una sola pestaña deliverable abierta en `/analytics`.

- [ ] **Step 7: Commit y push**

```bash
git add README.md THIRD_PARTY_NOTICES.md backend/tests/test_docker_compose.py
git commit -m "docs: explain field execution and project analytics"
git push origin codex/simple-ux-normalized-data
```

## Plan Self-Review

- Cobertura: los 15 apartados de la especificación están asignados a Tasks 1–10.
- Dependencias: inventario valorado precede AC; ejecución precede forecast; calculador analítico precede API y UI.
- Tipos: `ActivityActualState`, `ForecastActivityResult`, `EarnedValueSnapshot`, `CurvePoint` y `AnalyticsAlert` conservan los mismos nombres en productores y consumidores.
- UX: las pruebas cubren acción principal, defaults, confirmación, lenguaje sencillo, carga/error, tabla accesible y móvil.
- Integridad: las pruebas cubren corrección append-only, locks, eliminación, costos firmados, divisiones vacías y frontera read-only.
- No hay tareas de nómina, contabilidad, BIM, Monte Carlo ni ML prematuro.
