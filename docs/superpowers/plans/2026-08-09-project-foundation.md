# Project Foundation, Locations, Templates, and Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Build the professional four-step project onboarding flow with reusable clients, an official versioned Ecuador location catalog, editable starter templates, an atomic initial calendar/budget workflow, and a derived project dashboard.

**Architecture:** Extend the existing FastAPI/React/PostgreSQL modular monolith with bounded clients and templates modules, enrich locations and projects, and keep all cross-domain creation inside one explicit onboarding application service. Store source facts only; compose dashboard metrics from budgets, schedules, execution, and analytics without a duplicate dashboard table.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Pydantic 2, React 19, TypeScript 5.8, TanStack Query 5, Vitest, Testing Library, Playwright, Docker Compose.

## Global Constraints

- Preserve all current projects, resources, APUs, budgets, inventory, schedules, execution, analytics, audit records, and API contracts.
- Store money only as BIGINT cents and technical decimal values as NUMERIC(18,6) / decimal strings; never use floating point for domain calculations.
- Keep the application as a modular monolith; do not move budget, APU, or schedule logic into core.
- Use official, attributed, versioned Ecuador DPA data locally; runtime project creation must not depend on internet access.
- Default to Paccha — Cuenca — Azuay — Ecuador, while allowing any active loaded location.
- New project creation requires client, responsible name, project type, and location; legacy rows remain readable while incomplete.
- Templates create editable budget structure only; they never invent quantities, resource prices, or published totals.
- Automated values remain editable and no official or historical record is silently overwritten.
- Every mutation writes an audit event with the request correlation ID.
- Implement each behavior through a red-green-refactor cycle and commit after the focused regression suite passes.

---

## File Map

### Backend additions

- backend/app/clients/{models,schemas,repository,service,router}.py: reusable client domain.
- backend/app/templates/{models,schemas,repository,service,router}.py: project types and starter templates.
- backend/app/locations/importer.py: versioned, idempotent DPA importer.
- backend/app/locations/data/dpa_2026.csv: normalized official catalog snapshot.
- backend/app/projects/dashboard.py: derived dashboard read model.
- backend/migrations/versions/0009_project_foundation.py: additive schema/catalog migration.
- backend/tests/test_clients.py: client API and audit.
- backend/tests/test_location_catalog.py: DPA import and search.
- backend/tests/test_project_templates.py: project types/templates.
- backend/tests/test_project_onboarding.py: transaction and compatibility.
- backend/tests/test_project_dashboard.py: derived project overview.

### Backend modifications

- backend/app/locations/{models,schemas,repository,router,seed}.py: official hierarchy and search.
- backend/app/projects/{models,schemas,repository,service,router}.py: professional fields and onboarding.
- backend/app/budgets/service.py: internal draft budget builder without intermediate commit.
- backend/app/schedules/service.py: internal default calendar builder without intermediate commit.
- backend/app/core/seed.py: demo compatibility backfill using domain services.
- backend/app/main.py: register client and template routers.
- backend/tests/{test_migrations,test_schema,test_projects}.py: migration and compatibility coverage.

### Frontend additions

- frontend/src/modules/clients/ClientQuickCreate.tsx: inline client dialog.
- frontend/src/modules/locations/LocationSearch.tsx: accessible territorial search.
- frontend/src/modules/templates/TemplatePicker.tsx: template cards and chapter preview.
- frontend/src/modules/projects/projectDraft.ts: draft state and validation.
- frontend/src/modules/projects/ProjectWizard.tsx: four-step onboarding.
- frontend/src/modules/projects/ProjectDashboard.tsx: metrics, activities, alerts.
- frontend/tests/project-wizard.test.tsx and project-dashboard.test.tsx.
- frontend/e2e/project-onboarding.spec.ts.

### Frontend modifications

- frontend/src/shared/types.ts: new exact API contracts.
- frontend/src/app/App.tsx: /projects/:projectId route.
- frontend/src/modules/projects/{ProjectsPage,lastLocation}.tsx: wizard/list/navigation.
- frontend/src/styles/global.css: responsive wizard/dashboard.

### Documentation

- README.md: flow, schema, API, DPA attribution and operating guide.
- THIRD_PARTY_NOTICES.md: official dataset attribution.

---

### Task 1: Add the normalized foundation schema and migration

**Files:**
- Create: backend/app/clients/models.py
- Create: backend/app/templates/models.py
- Create: backend/migrations/versions/0009_project_foundation.py
- Modify: backend/app/locations/models.py:1-46
- Modify: backend/app/projects/models.py:23-61
- Modify: backend/tests/test_migrations.py
- Modify: backend/tests/test_schema.py
- Test: backend/tests/test_project_onboarding.py

**Interfaces:**
- Produces: Client, LocationCatalogRelease, ProjectType, ProjectTemplate, ProjectTemplateSection ORM classes and enriched Project columns.
- Consumes: existing Base, TimestampMixin, ArchiveMixin, Country, Province, Canton, Parish, Project, WorkClassification.

- [ ] **Step 1: Write the failing metadata and migration tests**

~~~python
def test_project_foundation_schema_has_normalized_relationships():
    assert Client.__table__.c.identification.unique is True
    assert next(iter(Project.__table__.c.client_id.foreign_keys)).target_fullname == "clients.id"
    assert next(iter(Project.__table__.c.project_type_id.foreign_keys)).target_fullname == "project_types.id"
    assert next(iter(ProjectTemplateSection.__table__.c.work_classification_id.foreign_keys)).target_fullname == "work_classifications.id"
    assert Parish.__table__.c.official_code.unique is True


def test_project_foundation_migration_is_the_single_head(tmp_path):
    command.upgrade(sqlite_config(tmp_path), "head")
    assert current_revision(tmp_path) == "0009"
    command.downgrade(sqlite_config(tmp_path), "0008")
~~~

- [ ] **Step 2: Run the focused tests and confirm RED**

~~~powershell
$root=(Get-Location).Path
docker run --rm --user root -e HOME=/tmp -v "$($root):/repo" -w /repo/backend arquiplanet-costos-backend sh -c "pip install -q pytest httpx hypothesis && pytest -q tests/test_migrations.py tests/test_schema.py tests/test_project_onboarding.py"
~~~

Expected: failures for missing revision 0009, tables, and project columns.

- [ ] **Step 3: Define focused ORM models**

~~~python
class Client(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "clients"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    client_type: Mapped[str] = mapped_column(String(20), default="person")
    identification: Mapped[str | None] = mapped_column(String(30), unique=True)
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)


class LocationCatalogRelease(Base):
    __tablename__ = "location_catalog_releases"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_name: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(40), unique=True)
    effective_date: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
~~~

Add official_code, source_release_id, is_active, search_name, and parish_type exactly as defined in the design. Add client_id, responsible_name, project_type_id, approx_area, floor_count, and tentative_start_date to Project. Use RESTRICT for catalog/client/type FKs.

- [ ] **Step 4: Implement additive migration 0009**

~~~python
revision = "0009"
down_revision = "0008"

def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("display_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("client_type", sa.String(20), nullable=False),
        sa.Column("identification", sa.String(30), nullable=True, unique=True),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("client_type IN ('person','company')", name="ck_clients_type"),
    )
    op.create_index("ix_clients_display_number", "clients", ["display_number"])
    op.create_index("ix_clients_name", "clients", ["name"])
    op.create_table(
        "project_types",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(50), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "location_catalog_releases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_name", sa.String(160), nullable=False),
        sa.Column("version", sa.String(40), nullable=False, unique=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False, unique=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "project_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("project_type_id", sa.Uuid(), sa.ForeignKey("project_types.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "project_template_sections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("project_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("work_classification_id", sa.Uuid(), sa.ForeignKey("work_classifications.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name_override", sa.String(255), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("template_id", "work_classification_id", name="uq_template_classification"),
    )
    op.create_index("ix_project_template_sections_template", "project_template_sections", ["template_id", "sort_order"])
    op.add_column("projects", sa.Column("client_id", sa.Uuid(), nullable=True))
    op.add_column("projects", sa.Column("responsible_name", sa.String(255), nullable=True))
    op.add_column("projects", sa.Column("project_type_id", sa.Uuid(), nullable=True))
    op.add_column("projects", sa.Column("approx_area", sa.Numeric(18, 6), nullable=True))
    op.add_column("projects", sa.Column("floor_count", sa.Integer(), nullable=True))
    op.add_column("projects", sa.Column("tentative_start_date", sa.Date(), nullable=True))
    op.create_foreign_key(
        "fk_projects_client", "projects", "clients",
        ["client_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_projects_project_type", "projects", "project_types",
        ["project_type_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_check_constraint("ck_projects_area_positive", "projects", "approx_area IS NULL OR approx_area > 0")
    op.create_check_constraint("ck_projects_floor_count_positive", "projects", "floor_count IS NULL OR floor_count > 0")

def downgrade() -> None:
    op.drop_constraint("ck_projects_floor_count_positive", "projects", type_="check")
    op.drop_constraint("ck_projects_area_positive", "projects", type_="check")
    op.drop_constraint("fk_projects_project_type", "projects", type_="foreignkey")
    op.drop_constraint("fk_projects_client", "projects", type_="foreignkey")
    for name in ("tentative_start_date", "floor_count", "approx_area", "project_type_id", "responsible_name", "client_id"):
        op.drop_column("projects", name)
    op.drop_index("ix_project_template_sections_template", table_name="project_template_sections")
    op.drop_table("project_template_sections")
    op.drop_table("project_templates")
    op.drop_table("location_catalog_releases")
    op.drop_table("project_types")
    op.drop_index("ix_clients_name", table_name="clients")
    op.drop_index("ix_clients_display_number", table_name="clients")
    op.drop_table("clients")
~~~

Add the location metadata columns and their FKs/indexes in the same upgrade before loading catalog rows; remove them after clearing source-release references in downgrade. The migration test must assert every added column and constraint by name.

- [ ] **Step 5: Run focused tests and confirm GREEN**

Run the Step 2 command. Expected: all selected tests pass and Alembic reports 0009 (head).

- [ ] **Step 6: Commit**

~~~powershell
git add backend/app/clients/models.py backend/app/templates/models.py backend/app/locations/models.py backend/app/projects/models.py backend/migrations/versions/0009_project_foundation.py backend/tests/test_migrations.py backend/tests/test_schema.py backend/tests/test_project_onboarding.py
git commit -m "feat: add normalized project foundation schema"
~~~

---

### Task 2: Import and search the official Ecuador DPA catalog

**Files:**
- Create: backend/app/locations/importer.py
- Create: backend/app/locations/data/dpa_2026.csv
- Create: backend/tests/test_location_catalog.py
- Modify: backend/app/locations/{repository,schemas,router,seed}.py
- Modify: THIRD_PARTY_NOTICES.md

**Interfaces:**
- Produces: import_location_catalog(session, rows, release) -> LocationCatalogRelease.
- Produces: search_locations(session, query, limit) -> list[Parish].
- Produces: get_default_location(session) -> Parish.
- Produces repository helpers: upsert_country(session, row, release_id), upsert_province(session, row, country_id, release_id), upsert_canton(session, row, province_id, release_id), and upsert_parish(session, row, canton_id, release_id).
- Produces API: /locations/search, national hierarchy, /locations/default, /locations/catalog-release.
- Consumes: location ORM metadata from Task 1.

- [ ] **Step 1: Add failing importer/search/API tests**

~~~python
def test_catalog_import_is_idempotent_and_finds_paccha(client, session):
    first = seed_location_catalog(session)
    second = seed_location_catalog(session)
    assert first.id == second.id
    response = client.get("/api/v1/locations/search", params={"q": "pac", "limit": 20})
    assert response.status_code == 200
    paccha = next(item for item in response.json() if item["name"] == "Paccha")
    assert paccha["label"] == "Paccha — Cuenca — Azuay — Ecuador"
    assert paccha["official_code"] == "010160"


def test_default_location_is_paccha(client):
    body = client.get("/api/v1/locations/default").json()
    assert body["official_code"] == "010160"
~~~

- [ ] **Step 2: Run tests and confirm RED**

Run the backend Docker command from Task 1 with tests/test_location_catalog.py and tests/test_locations.py. Expected: missing importer and 404 routes.

- [ ] **Step 3: Add the attributed normalized data snapshot**

Use UTF-8 CSV columns:

~~~csv
country_code,country_name,province_code,province_name,canton_code,canton_name,parish_code,parish_name,parish_type
EC,Ecuador,01,Azuay,0101,Cuenca,010160,Paccha,rural
~~~

Populate every active province/canton/parish row from INEC's `Clasificador Geográfico Estadístico 2026`, updated 2025-12-31 (`https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2026.pdf`). Cross-check territorial names and license metadata against the Ministry of Government open-data release updated 2026-02-13 (`https://www.datosabiertos.gob.ec/dataset/organizacion-territorial-parroquial`). Record the exact source URL, effective date, download date, transformation note, and SHA-256 in `LocationCatalogRelease`; add the source attribution and CC Attribution notice without implying government endorsement.

- [ ] **Step 4: Implement idempotent import and bounded search**

~~~python
@dataclass(frozen=True)
class CatalogReleaseInput:
    source_name: str
    version: str
    effective_date: date
    source_url: str
    checksum: str


def import_location_catalog(
    session: Session,
    rows: Iterable[LocationRow],
    release: CatalogReleaseInput,
) -> LocationCatalogRelease:
    existing = session.scalar(
        select(LocationCatalogRelease).where(
            LocationCatalogRelease.checksum == release.checksum
        )
    )
    if existing:
        return existing
    stored = LocationCatalogRelease(**asdict(release), imported_at=datetime.now(UTC))
    session.add(stored)
    session.flush()
    active_codes: set[str] = set()
    for row in rows:
        country = repository.upsert_country(session, row, stored.id)
        province = repository.upsert_province(session, row, country.id, stored.id)
        canton = repository.upsert_canton(session, row, province.id, stored.id)
        parish = repository.upsert_parish(session, row, canton.id, stored.id)
        active_codes.add(parish.official_code)
    repository.deactivate_missing_parishes(session, active_codes)
    session.flush()
    return stored
~~~

Each upsert validates official-code prefixes, updates names/source metadata, and uses a deterministic UUID derived from level plus official code. Normalize search with Unicode NFKD and casefold in Python. Limit results to 50.

- [ ] **Step 5: Run focused tests GREEN**

Expected: importer/search/location regressions pass, pac finds Paccha, and old canton endpoints remain compatible.

- [ ] **Step 6: Commit**

~~~powershell
git add backend/app/locations backend/tests/test_location_catalog.py backend/tests/test_locations.py THIRD_PARTY_NOTICES.md
git commit -m "feat: import official Ecuador location catalog"
~~~

---

### Task 3: Implement reusable clients with audit history

**Files:**
- Create: backend/app/clients/{__init__,schemas,repository,service,router}.py
- Create: backend/tests/test_clients.py
- Modify: backend/app/main.py:48-60

**Interfaces:**
- Produces: build_client, create_client, update_client, archive_client, require_client.
- Produces: GET/POST/PATCH/archive client API from the design.
- Consumes: Client from Task 1, next_number, write_audit_event, DomainError.

- [ ] **Step 1: Write failing API/audit tests**

~~~python
def test_create_search_update_and_archive_client(client):
    created = client.post(
        "/api/v1/clients",
        json={"name": "María Vega", "client_type": "person", "email": "maria@example.com"},
    )
    assert created.status_code == 201
    assert client.get("/api/v1/clients", params={"q": "vega"}).json()[0]["id"] == created.json()["id"]
    updated = client.patch(
        "/api/v1/clients/" + created.json()["id"],
        json={"phone": "+593 99 000 0000"},
    )
    assert updated.status_code == 200
    assert client.post("/api/v1/clients/" + created.json()["id"] + "/archive").status_code == 200
    events = client.get("/api/v1/audit", params={"entity_type": "client"}).json()
    assert [event["action"] for event in events] == ["create", "update", "archive"]
~~~

- [ ] **Step 2: Run tests and confirm RED**

Run tests/test_clients.py. Expected: import errors or 404 /clients.

- [ ] **Step 3: Implement schemas and service invariants**

~~~python
class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    client_type: Literal["person", "company"] = "person"
    identification: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = None
    notes: str | None = None


def build_client(session: Session, data: ClientCreate, correlation_id: UUID) -> Client:
    name = data.name.strip()
    if not name:
        raise DomainError("VALIDATION_ERROR", "Escribe el nombre del cliente.", 422, "name")
    if data.identification and repository.by_identification(session, data.identification):
        raise DomainError(
            "CLIENT_IDENTIFICATION_EXISTS",
            "Ya existe un cliente con esa identificación.",
            409,
            "identification",
        )
    payload = data.model_dump()
    payload["name"] = name
    client = Client(display_number=next_number(session, "client"), **payload)
    session.add(client)
    session.flush()
    write_audit_event(session, entity_type="client", entity_id=client.id, action="create", before=None, after=snapshot(client), correlation_id=correlation_id)
    return client
~~~

Public create/update/archive functions commit once. build_client never commits so onboarding can reuse it atomically.

- [ ] **Step 4: Register router and run focused tests GREEN**

Run tests/test_clients.py tests/test_audit.py tests/test_architecture.py. Expected: all pass.

- [ ] **Step 5: Commit**

~~~powershell
git add backend/app/clients backend/app/main.py backend/tests/test_clients.py
git commit -m "feat: add reusable audited clients"
~~~

---

### Task 4: Expose project types and starter templates

**Files:**
- Create: backend/app/templates/{__init__,schemas,repository,service,router}.py
- Create: backend/tests/test_project_templates.py
- Modify: backend/app/core/seed.py
- Modify: backend/app/main.py:48-62

**Interfaces:**
- Produces: require_project_type, require_template, list_templates, apply_template.
- Produces API: /project-types, /project-templates, /project-templates/{id}.
- Consumes: Task 1 models, WORK_CLASSIFICATIONS, existing budget models/services.

- [ ] **Step 1: Write failing filtering and structure tests**

~~~python
def test_system_templates_are_filtered_by_project_type(client):
    project_types = client.get("/api/v1/project-types").json()
    vivienda = next(item for item in project_types if item["key"] == "vivienda")
    templates = client.get(
        "/api/v1/project-templates",
        params={"project_type_id": vivienda["id"]},
    ).json()
    assert [item["name"] for item in templates] == [
        "Vivienda básica",
        "Vivienda de dos plantas",
    ]
    assert all(item["sections"] for item in templates)


def test_template_sections_reference_catalog_ids(client):
    template = client.get("/api/v1/project-templates").json()[0]
    assert all(section["work_classification_id"] for section in template["sections"])
~~~

- [ ] **Step 2: Run tests and confirm RED**

Expected: 404 project-type/template endpoints.

- [ ] **Step 3: Seed deterministic catalogs and implement reads**

~~~python
PROJECT_TYPES = (
    ("vivienda", "Vivienda"),
    ("edificio", "Edificio"),
    ("remodelacion", "Remodelación"),
    ("ampliacion", "Ampliación"),
    ("otro", "Otro"),
)

TEMPLATE_CLASSIFICATIONS = {
    "vivienda_basica": ("preliminares", "cimentacion", "mamposteria", "acabados", "hidrosanitarias", "electrico", "exteriores"),
    "vivienda_dos_plantas": ("preliminares", "cimentacion", "estructura_metalica", "mamposteria", "acabados", "hidrosanitarias", "electrico", "exteriores"),
    "remodelacion": ("preliminares", "mamposteria", "acabados", "hidrosanitarias", "electrico"),
    "edificio_pequeno": ("preliminares", "cimentacion", "estructura_metalica", "mamposteria", "acabados", "hidrosanitarias", "electrico", "exteriores"),
}
~~~

Use deterministic UUIDs and DB-backed names/sort order. apply_template creates one draft budget and one empty section per template section, with zero totals and no budget items.

- [ ] **Step 4: Run focused tests GREEN**

Run tests/test_project_templates.py tests/test_seed.py tests/test_budgets.py. Expected: all pass and no published monetary values are created.

- [ ] **Step 5: Commit**

~~~powershell
git add backend/app/templates backend/app/core/seed.py backend/app/main.py backend/tests/test_project_templates.py backend/tests/test_seed.py
git commit -m "feat: add editable project starter templates"
~~~

---

### Task 5: Build atomic project onboarding and expanded project contracts

**Files:**
- Modify: backend/app/projects/schemas.py:10-50
- Modify: backend/app/projects/repository.py
- Modify: backend/app/projects/service.py:25-61
- Modify: backend/app/projects/router.py
- Modify: backend/app/budgets/service.py:100-138
- Modify: backend/app/schedules/service.py:452-477
- Modify: backend/app/core/seed.py
- Modify: backend/tests/conftest.py
- Modify: backend/tests/test_project_onboarding.py
- Modify: backend/tests/test_projects.py

**Interfaces:**
- Produces: ProjectOnboardingCreate, ProjectOnboardingRead, onboard_project.
- Produces: build_project, build_budget, build_calendar; each flush-only and audit-aware.
- Consumes: Tasks 2–4 validation/build functions.

- [ ] **Step 1: Write failing contract, atomicity, and legacy tests**

~~~python
@pytest.fixture
def foundation_catalog(client):
    created_client = client.post(
        "/api/v1/clients",
        json={"name": "María Vega", "client_type": "person"},
    ).json()
    project_type = next(
        item for item in client.get("/api/v1/project-types").json()
        if item["key"] == "vivienda"
    )
    paccha = client.get("/api/v1/locations/default").json()
    template = next(
        item for item in client.get(
            "/api/v1/project-templates",
            params={"project_type_id": project_type["id"]},
        ).json()
        if item["key"] == "vivienda_basica"
    )
    return {
        "name": "Casa Paccha",
        "description": "Vivienda unifamiliar",
        "client_id": created_client["id"],
        "new_client": None,
        "responsible_name": "Arq. Jostin",
        "project_type_id": project_type["id"],
        "parish_id": paccha["id"],
        "address": "Paccha, Cuenca",
        "approx_area": "120.000000",
        "floor_count": 1,
        "tentative_start_date": "2026-09-01",
        "base_date": "2026-08-09",
        "template_id": template["id"],
    }


def test_onboarding_creates_project_calendar_and_template_budget(client, foundation_catalog):
    response = client.post("/api/v1/projects/onboard", json=foundation_catalog)
    assert response.status_code == 201
    body = response.json()
    assert body["project"]["parish"] == "Paccha"
    assert body["default_calendar_id"]
    budget = client.get("/api/v1/budgets/" + body["initial_budget_id"]).json()
    assert budget["status"] == "draft"
    assert budget["total_cents"] == 0
    assert budget["sections"] and all(not section["items"] for section in budget["sections"])


def test_onboarding_rolls_back_everything_on_template_failure(session, foundation_catalog, monkeypatch):
    before = (
        session.scalar(select(func.count(Project.id))),
        session.scalar(select(func.count(WorkCalendar.id))),
        session.scalar(select(func.count(Budget.id))),
    )
    monkeypatch.setattr(template_service, "apply_template", Mock(side_effect=RuntimeError("boom")))
    with pytest.raises(RuntimeError, match="boom"):
        project_service.onboard_project(
            session,
            ProjectOnboardingCreate.model_validate(foundation_catalog),
            uuid4(),
        )
    after = (
        session.scalar(select(func.count(Project.id))),
        session.scalar(select(func.count(WorkCalendar.id))),
        session.scalar(select(func.count(Budget.id))),
    )
    assert after == before


def test_legacy_project_without_client_remains_readable(client):
    cuenca = next(
        item for item in client.get(
            "/api/v1/locations/cantons", params={"province": "Azuay"}
        ).json()
        if item["name"] == "Cuenca"
    )
    legacy_project = client.post(
        "/api/v1/projects",
        json={
            "name": "Proyecto anterior",
            "canton_id": cuenca["id"],
            "base_date": "2026-08-01",
        },
    ).json()
    body = client.get("/api/v1/projects/" + legacy_project["id"]).json()
    assert body["client"] is None
    assert body["needs_profile_completion"] is True
~~~

- [ ] **Step 2: Run focused tests and confirm RED**

Expected: missing onboarding schema/route and professional fields.

- [ ] **Step 3: Expand exact schemas**

~~~python
class ProjectOnboardingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    client_id: UUID | None = None
    new_client: ClientCreate | None = None
    responsible_name: str = Field(min_length=1, max_length=255)
    project_type_id: UUID
    parish_id: UUID
    address: str | None = None
    approx_area: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    floor_count: int | None = Field(default=None, gt=0)
    tentative_start_date: date | None = None
    base_date: date
    template_id: UUID | None = None

    @model_validator(mode="after")
    def exactly_one_client_source(self):
        if (self.client_id is None) == (self.new_client is None):
            raise ValueError("Selecciona un cliente o crea uno nuevo.")
        return self
~~~

Add nested ClientSummary, ProjectTypeRead, full location fields, and needs_profile_completion to ProjectRead without removing existing fields.

- [ ] **Step 4: Extract flush-only builders and one transaction**

~~~python
def onboard_project(
    session: Session,
    data: ProjectOnboardingCreate,
    correlation_id: UUID,
) -> ProjectOnboardingResult:
    try:
        client = require_client(session, data.client_id) if data.client_id else build_client(session, data.new_client, correlation_id)
        project_type = require_project_type(session, data.project_type_id)
        parish = require_active_parish(session, data.parish_id)
        template = require_template(session, data.template_id) if data.template_id else None
        validate_template_type(template, project_type)
        project = build_project(session, data.to_project_create(client.id, parish.canton_id), correlation_id)
        calendar = build_calendar(session, default_calendar_payload(project.id), correlation_id)
        budget = apply_template(session, project, template, data.base_date, correlation_id) if template else None
        session.commit()
        return ProjectOnboardingResult(
            project=project,
            default_calendar_id=calendar.id,
            initial_budget_id=budget.id if budget else None,
            applied_template_id=template.id if template else None,
        )
    except Exception:
        session.rollback()
        raise
~~~

Default calendar is Monday–Saturday, America/Guayaquil, eight hours per day and immediately editable.

- [ ] **Step 5: Run onboarding/project/budget/schedule regressions GREEN**

Run tests/test_project_onboarding.py tests/test_projects.py tests/test_budgets.py tests/test_schedules.py tests/test_audit.py. Expected: all pass.

- [ ] **Step 6: Commit**

~~~powershell
git add backend/app/projects backend/app/budgets/service.py backend/app/schedules/service.py backend/app/core/seed.py backend/tests/conftest.py backend/tests/test_project_onboarding.py backend/tests/test_projects.py
git commit -m "feat: onboard projects atomically"
~~~

---

### Task 6: Compose the project dashboard from real domain data

**Files:**
- Create: backend/app/projects/dashboard.py
- Create: backend/tests/test_project_dashboard.py
- Modify: backend/app/projects/schemas.py
- Modify: backend/app/projects/router.py

**Interfaces:**
- Produces: get_project_dashboard(session, project_id, as_of) -> ProjectDashboardRead.
- Produces: GET /projects/{project_id}/dashboard?as_of=YYYY-MM-DD.
- Consumes: budgets, schedule forecast/actual state, analytics overview/alerts; performs no writes.

- [ ] **Step 1: Write failing empty and populated dashboard tests**

~~~python
from tests.test_execution import planned_project  # noqa: F401


def test_dashboard_explains_missing_sources(client, foundation_catalog):
    payload = {**foundation_catalog, "template_id": None}
    professional_project = client.post(
        "/api/v1/projects/onboard", json=payload
    ).json()["project"]
    body = client.get(
        "/api/v1/projects/" + professional_project["id"] + "/dashboard",
        params={"as_of": "2026-08-09"},
    ).json()
    assert body["budget_total_cents"] is None
    assert body["physical_progress_percent"] is None
    assert "BUDGET_MISSING" in body["warning_codes"]
    assert "SCHEDULE_MISSING" in body["warning_codes"]


def test_dashboard_returns_only_actionable_real_metrics(client, planned_project):
    project_id = planned_project.project_id
    body = client.get(
        "/api/v1/projects/" + project_id + "/dashboard",
        params={"as_of": "2026-08-13"},
    ).json()
    assert body["budget_total_cents"] == 100_000
    assert len(body["upcoming_activities"]) <= 5
    assert body["planned_start"]
    assert body["forecast_finish"]
~~~

- [ ] **Step 2: Run tests and confirm RED**

Expected: 404 dashboard route.

- [ ] **Step 3: Implement a read-only composition service**

~~~python
class ProjectDashboardRead(BaseModel):
    project_id: UUID
    as_of: date
    budget_total_cents: int | None
    physical_progress_percent: Decimal | None
    economic_progress_percent: Decimal | None
    planned_start: date | None
    forecast_finish: date | None
    delay_days: int | None
    upcoming_activities: list[UpcomingActivityRead]
    alerts: list[ProjectAlertRead]
    warning_codes: list[str]


def get_project_dashboard(
    session: Session,
    project_id: UUID,
    as_of: date,
) -> ProjectDashboardRead:
    project = require_project(session, project_id)
    budget = latest_relevant_budget(session, project.id)
    schedule = active_schedule_for_project(session, project.id)
    return compose_dashboard(session, project, budget, schedule, as_of)
~~~

Economic progress is actual cost divided by current budget total times 100 when the denominator is positive. Delay compares forecast finish with baseline finish; without a baseline return null plus BASELINE_MISSING. Reuse analytics calculators and forecast functions; do not duplicate formulas.

- [ ] **Step 4: Run dashboard and analytics tests GREEN**

Run tests/test_project_dashboard.py tests/test_analytics.py tests/test_schedule_forecast.py. Expected: all pass.

- [ ] **Step 5: Commit**

~~~powershell
git add backend/app/projects/dashboard.py backend/app/projects/schemas.py backend/app/projects/router.py backend/tests/test_project_dashboard.py
git commit -m "feat: expose derived project dashboard"
~~~

---

### Task 7: Build the accessible four-step project wizard

**Files:**
- Create: frontend/src/modules/clients/ClientQuickCreate.tsx
- Create: frontend/src/modules/locations/LocationSearch.tsx
- Create: frontend/src/modules/templates/TemplatePicker.tsx
- Create: frontend/src/modules/projects/projectDraft.ts
- Create: frontend/src/modules/projects/ProjectWizard.tsx
- Create: frontend/tests/project-wizard.test.tsx
- Modify: frontend/src/shared/types.ts
- Modify: frontend/src/modules/projects/lastLocation.ts
- Modify: frontend/src/modules/projects/ProjectsPage.tsx

**Interfaces:**
- Produces: ProjectWizard, LocationSearch, ClientQuickCreate, TemplatePicker.
- Consumes APIs from Tasks 2–5.

- [ ] **Step 1: Write failing user-flow tests**

~~~tsx
const projectType = { id: "type-vivienda", key: "vivienda", name: "Vivienda", sort_order: 1, is_active: true };
const paccha = { id: "parish-paccha", official_code: "010160", name: "Paccha", parish_type: "rural", label: "Paccha — Cuenca — Azuay — Ecuador", canton_id: "canton-cuenca", canton: "Cuenca", province: "Azuay", country: "Ecuador" };
const template = { id: "template-vivienda-basica", key: "vivienda_basica", name: "Vivienda básica", description: "Estructura inicial", project_type_id: projectType.id, sections: [{ id: "section-1", work_classification_id: "classification-preliminares", name: "Preliminares", sort_order: 1 }] };

function renderProjects(onboardingError?: Error) {
  const get = vi.spyOn(api, "get").mockImplementation((path) => {
    if (path === "/projects") return Promise.resolve([]);
    if (path === "/clients") return Promise.resolve([]);
    if (path === "/locations/default") return Promise.resolve(paccha);
    if (path.startsWith("/locations/search")) return Promise.resolve([paccha]);
    if (path === "/project-types") return Promise.resolve([projectType]);
    if (path.startsWith("/project-templates")) return Promise.resolve([template]);
    throw new Error("Ruta GET inesperada: " + path);
  });
  const post = vi.spyOn(api, "post").mockImplementation((path) => {
    if (path !== "/projects/onboard") throw new Error("Ruta POST inesperada: " + path);
    if (onboardingError) return Promise.reject(onboardingError);
    return Promise.resolve({ project: { id: "project-1", name: "Casa Paccha" }, default_calendar_id: "calendar-1", initial_budget_id: "budget-1", applied_template_id: template.id });
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return { post, ...render(<MemoryRouter><QueryClientProvider client={queryClient}><ProjectsPage /></QueryClientProvider></MemoryRouter>) };
}

it("crea una obra desde Paccha con cliente nuevo y plantilla", async () => {
  const user = userEvent.setup();
  const { post } = renderProjects();
  await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
  await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa Paccha");
  await user.type(screen.getByLabelText("Arquitecto o responsable"), "Arq. Jostin");
  await user.click(screen.getByRole("button", { name: "Crear cliente" }));
  await user.type(screen.getByLabelText("Nombre del cliente"), "María Vega");
  await user.click(screen.getByRole("button", { name: "Usar este cliente" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  expect(screen.getByLabelText("Ubicación")).toHaveValue("Paccha — Cuenca — Azuay — Ecuador");
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.selectOptions(screen.getByLabelText("Tipo de proyecto"), projectType.id);
  await user.type(screen.getByLabelText("Área aproximada"), "120");
  await user.type(screen.getByLabelText("Número de plantas"), "1");
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.click(screen.getByRole("radio", { name: "Vivienda básica" }));
  await user.click(screen.getByRole("button", { name: "Revisar proyecto" }));
  await user.click(screen.getByRole("button", { name: "Crear proyecto" }));
  expect(post).toHaveBeenCalledWith(
    "/projects/onboard",
    expect.objectContaining({ template_id: template.id, parish_id: paccha.id, new_client: expect.objectContaining({ name: "María Vega" }) }),
  );
});

it("conserva el borrador completo cuando la API falla", async () => {
  const user = userEvent.setup();
  renderProjects(new ApiError("Sin conexión", 503));
  await user.click(screen.getByRole("button", { name: "Nuevo proyecto" }));
  await user.type(screen.getByLabelText("Nombre del proyecto"), "Casa Paccha");
  await user.type(screen.getByLabelText("Arquitecto o responsable"), "Arq. Jostin");
  await user.click(screen.getByRole("button", { name: "Crear cliente" }));
  await user.type(screen.getByLabelText("Nombre del cliente"), "María Vega");
  await user.click(screen.getByRole("button", { name: "Usar este cliente" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.selectOptions(screen.getByLabelText("Tipo de proyecto"), projectType.id);
  await user.click(screen.getByRole("button", { name: "Continuar" }));
  await user.click(screen.getByRole("radio", { name: "Sin plantilla" }));
  await user.click(screen.getByRole("button", { name: "Revisar proyecto" }));
  await user.click(screen.getByRole("button", { name: "Crear proyecto" }));
  await user.click(screen.getByRole("button", { name: "Volver a datos del proyecto" }));
  expect(screen.getByLabelText("Nombre del proyecto")).toHaveValue("Casa Paccha");
});
~~~

- [ ] **Step 2: Run frontend test and confirm RED**

~~~powershell
Set-Location frontend
npm test -- --run tests/project-wizard.test.tsx tests/projects.test.tsx
~~~

Expected: missing components and contracts.

- [ ] **Step 3: Define exact typed draft and validation**

~~~ts
export type ProjectDraft = {
  name: string;
  description: string;
  clientId: string;
  newClient: ClientCreate | null;
  responsibleName: string;
  location: LocationSearchResult | null;
  address: string;
  projectTypeId: string;
  approxArea: string;
  floorCount: string;
  tentativeStartDate: string;
  baseDate: string;
  templateId: string | null;
};

export const initialProjectDraft = (
  defaultLocation: LocationSearchResult | null,
): ProjectDraft => ({
  name: "",
  description: "",
  clientId: "",
  newClient: null,
  responsibleName: "",
  location: defaultLocation,
  address: "",
  projectTypeId: "",
  approxArea: "",
  floorCount: "",
  tentativeStartDate: "",
  baseDate: todayIso(),
  templateId: null,
});
~~~

Validate only the active step, normalize decimal strings without Number, and construct the exact backend payload on final review.

- [ ] **Step 4: Implement accessible state flow**

Use a semantic ordered step indicator, one form per active step, aria-live for search results, keyboard-selectable locations, focus return after the client dialog, and Back/Continue buttons. No server mutation occurs before final confirmation.

- [ ] **Step 5: Run wizard/project tests GREEN**

Expected: new tests and existing projects.test.tsx pass.

- [ ] **Step 6: Commit**

~~~powershell
git add frontend/src/modules/clients frontend/src/modules/locations frontend/src/modules/templates frontend/src/modules/projects frontend/src/shared/types.ts frontend/tests/project-wizard.test.tsx frontend/tests/projects.test.tsx
git commit -m "feat: add guided project onboarding"
~~~

---

### Task 8: Add the project dashboard and responsive visual system

**Files:**
- Create: frontend/src/modules/projects/ProjectDashboard.tsx
- Create: frontend/tests/project-dashboard.test.tsx
- Modify: frontend/src/app/App.tsx
- Modify: frontend/src/modules/projects/ProjectsPage.tsx
- Modify: frontend/src/styles/global.css

**Interfaces:**
- Produces route /projects/:projectId and ProjectDashboard.
- Consumes ProjectDashboardRead from Task 6 and project cards from Task 7.

- [ ] **Step 1: Write failing populated/empty/error tests**

~~~tsx
const baseDashboard: ProjectDashboardRead = {
  project_id: "project-1",
  as_of: "2026-08-09",
  budget_total_cents: null,
  physical_progress_percent: null,
  economic_progress_percent: null,
  planned_start: null,
  forecast_finish: null,
  delay_days: null,
  upcoming_activities: [],
  alerts: [],
  warning_codes: [],
};

function renderDashboard(overrides: Partial<ProjectDashboardRead>) {
  vi.spyOn(api, "get").mockResolvedValue({ ...baseDashboard, ...overrides });
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ProjectDashboard projectId="project-1" />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

it("muestra métricas reales y próximas actividades", async () => {
  renderDashboard({
    budget_total_cents: 12500000,
    physical_progress_percent: "32.50",
    delay_days: 3,
  });
  expect(await screen.findByText("$125.000,00")).toBeInTheDocument();
  expect(screen.getByText("32,5%")).toBeInTheDocument();
  expect(screen.getByText("3 días de retraso")).toBeInTheDocument();
});

it("explica N/D y ofrece la siguiente acción", async () => {
  renderDashboard({
    budget_total_cents: null,
    warning_codes: ["BUDGET_MISSING"],
  });
  expect(await screen.findByText("N/D")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Crear presupuesto" })).toHaveAttribute("href", "/budgets");
});
~~~

- [ ] **Step 2: Run tests and confirm RED**

Run npm test -- --run tests/project-dashboard.test.tsx tests/app.test.tsx. Expected: missing route/component.

- [ ] **Step 3: Implement actionable dashboard cards**

Render budget, physical/economic progress, start, forecast finish, delay, 3–5 activities, and alerts. Use N/D plus one sentence and one action for unavailable facts. Never calculate cents or percentages in React; format backend values only.

- [ ] **Step 4: Add intentional responsive styling**

Desktop uses a compact metric grid and two-column activity/alert region. Tablet collapses to two cards per row. Mobile uses one card per row, a controlled horizontal step strip, full-width primary actions, 44 px targets, and no page-level horizontal overflow. Preserve the existing Arquiplanet typography and green/copper palette.

- [ ] **Step 5: Run frontend tests, build, and lint GREEN**

~~~powershell
Set-Location frontend
npm test -- --run
npm run build
npm run lint
~~~

Expected: all commands exit 0.

- [ ] **Step 6: Commit**

~~~powershell
git add frontend/src/modules/projects/ProjectDashboard.tsx frontend/src/app/App.tsx frontend/src/modules/projects/ProjectsPage.tsx frontend/src/styles/global.css frontend/tests/project-dashboard.test.tsx frontend/tests/app.test.tsx
git commit -m "feat: add responsive project dashboard"
~~~

---

### Task 9: Document, migrate Docker data, and verify the complete increment

**Files:**
- Create: frontend/e2e/project-onboarding.spec.ts
- Modify: README.md
- Modify: backend/tests/test_architecture.py
- Modify: backend/tests/test_docker_compose.py

**Interfaces:**
- Consumes every prior task.
- Produces verified migration 0009, user documentation, diagrams, and browser evidence.

- [ ] **Step 1: Add failing end-to-end acceptance test**

~~~ts
test("project onboarding and dashboard work on desktop and mobile", async ({ page }) => {
  await page.goto("/projects");
  await page.getByRole("button", { name: "Nuevo proyecto" }).click();
  await page.getByLabel("Nombre del proyecto").fill("Vivienda E2E Paccha");
  await page.getByLabel("Arquitecto o responsable").fill("Arq. E2E");
  await page.getByRole("button", { name: "Crear cliente" }).click();
  await page.getByLabel("Nombre del cliente").fill("Cliente E2E");
  await page.getByRole("button", { name: "Usar este cliente" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page.getByLabel("Ubicación")).toHaveValue(/Paccha/);
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByLabel("Tipo de proyecto").selectOption({ label: "Vivienda" });
  await page.getByLabel("Área aproximada").fill("120");
  await page.getByLabel("Número de plantas").fill("1");
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByRole("radio", { name: "Vivienda básica" }).check();
  await page.getByRole("button", { name: "Revisar proyecto" }).click();
  await page.getByRole("button", { name: "Crear proyecto" }).click();
  await expect(page.getByRole("heading", { name: "Vivienda E2E Paccha" })).toBeVisible();
  const fit = await page.evaluate(() => ({
    client: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  expect(fit.scroll).toBeLessThanOrEqual(fit.client);
});
~~~

Run before rebuilding containers. Expected: failure until current source is built into backend/frontend images.

- [ ] **Step 2: Update README with authoritative contracts**

Document module tree, onboarding transaction, ER additions, DPA source/version/checksum/update process, four-step guide, dashboard N/D semantics, legacy completion notice, and verification/backup commands. Update Mermaid ER, class, use-case, and sequence diagrams rather than adding contradictory diagrams.

- [ ] **Step 3: Run complete backend verification**

~~~powershell
docker compose build backend frontend
docker compose up -d
$root=(Get-Location).Path
docker run --rm --user root -e HOME=/tmp -v "$($root):/repo" -w /repo/backend arquiplanet-costos-backend sh -c "pip install -q pytest httpx hypothesis && pytest -q"
docker compose exec -T backend alembic current
docker compose exec -T backend alembic heads
~~~

Expected: full backend suite passes; current and heads both report 0009.

- [ ] **Step 4: Run complete frontend verification**

~~~powershell
Set-Location frontend
npm test -- --run
npm run build
npm run lint
npx playwright test e2e/project-onboarding.spec.ts e2e/cost-flow.spec.ts
Set-Location ..
~~~

Expected: all commands exit 0 on Chromium.

- [ ] **Step 5: Perform Playwright CLI visual QA**

Use the installed playwright skill and a named session. Check 1440×900, 1280×720, 768×1024, and 390×844. Exercise client creation, Paccha default/search, another location, template/no-template variants, dashboard empty/populated states, Back/Continue, and API failure retry. Capture trace and viewport screenshots under ignored output/playwright/project-foundation/. Require zero console errors, critical API responses 2xx, no clipped dialog/list, and no page-level horizontal overflow.

- [ ] **Step 6: Verify repository and commit**

~~~powershell
git diff --check
git status --short
git add README.md backend/tests/test_architecture.py backend/tests/test_docker_compose.py frontend/e2e/project-onboarding.spec.ts
git commit -m "docs: verify project foundation workflow"
~~~

- [ ] **Step 7: Audit the increment against the approved design**

Build a requirement-to-evidence table for all 14 acceptance criteria in docs/superpowers/specs/2026-08-09-project-foundation-design.md. Do not claim this increment complete if any row lacks a specific test, API result, migration result, or reviewed browser state. Keep the global objective active because spreadsheet-style budgeting, client PDFs, modern calendar/reprogramming, and two complete demo projects remain subsequent increments.

---

## Plan Self-Review

- Every design area maps to a task: schema (1), DPA (2), clients (3), types/templates (4), onboarding (5), dashboard API (6), wizard (7), dashboard UI (8), documentation/verification (9).
- The plan preserves existing modules and adds only files required by the approved increment.
- Names are consistent: Client, LocationCatalogRelease, ProjectType, ProjectTemplate, ProjectTemplateSection, ProjectOnboardingCreate, ProjectOnboardingRead, ProjectDashboardRead.
- Cross-domain writes use flush-only builders and one onboarding commit; dashboard stays read-only.
- No task creates monetary demonstration values, publishes a budget, or requires a runtime external API.
- Legacy nullability is explicit in the database while new-create validation is strict.
- Every task ends with focused tests and an intentional commit.
