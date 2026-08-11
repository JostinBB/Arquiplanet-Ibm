from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import BigInteger, Numeric, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
import pytest

from app.core.models import Base
from app.apus.models import Apu
from app.projects.models import Unit


EXPECTED_TABLES = {
    "projects",
    "units",
    "resources",
    "resource_prices",
    "apus",
    "apu_versions",
    "apu_components",
    "budgets",
    "budget_sections",
    "budget_items",
    "budget_adjustments",
    "audit_events",
    "external_references",
    "classification_references",
    "quantity_measurements",
    "code_counters",
    "countries",
    "provinces",
    "cantons",
    "parishes",
    "work_classifications",
    "warehouses",
    "warehouse_projects",
    "inventory_documents",
    "inventory_movements",
    "daily_reports",
    "daily_activity_entries",
    "execution_cost_entries",
    "clients",
    "location_catalog_releases",
    "project_types",
    "project_templates",
    "project_template_sections",
    "document_categories",
    "project_folders",
    "project_documents",
    "project_document_revisions",
    "document_tags",
    "project_document_tags",
}

EXPECTED_LIBRARY_COLUMNS = {
    "apus": {"scope", "project_id", "source_apu_id", "classification"},
    "apu_versions": {"indirect_rate", "other_indirect_cents", "unit_price_cents"},
    "apu_components": {"input_quantity"},
    "budget_sections": {"classification"},
}

CLASSIFICATION_CHECK = (
    "classification IS NULL OR classification IN "
    "('preliminares', 'drenes_subdrenes', 'hidrosanitarias', 'cimentacion', "
    "'estructura_metalica', 'mamposteria', 'acabados', 'electrico', 'exteriores')"
)
SCOPE_PROJECT_CHECK = (
    "(scope = 'general' AND project_id IS NULL) OR "
    "(scope = 'project' AND project_id IS NOT NULL)"
)


def test_model_registry_contains_all_domain_tables():
    assert EXPECTED_TABLES <= set(Base.metadata.tables)


def test_document_tag_bridge_enforces_same_project_on_both_parents():
    bridge = Base.metadata.tables["project_document_tags"]
    tags = Base.metadata.tables["document_tags"]

    assert "project_id" in bridge.c
    foreign_column_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in bridge.foreign_key_constraints
    }
    assert foreign_column_sets == {
        ("document_id", "project_id"),
        ("tag_id", "project_id"),
    }
    assert any(
        constraint.name == "uq_document_tags_id_project"
        and {column.name for column in constraint.columns} == {"id", "project_id"}
        for constraint in tags.constraints
    )


def test_project_foundation_models_are_normalized_and_exact():
    tables = Base.metadata.tables
    projects = tables["projects"]
    parishes = tables["parishes"]
    template_sections = tables["project_template_sections"]

    assert {
        "client_id",
        "responsible_name",
        "project_type_id",
        "approx_area",
        "floor_count",
        "tentative_start_date",
    } <= set(projects.c.keys())
    assert next(iter(projects.c.client_id.foreign_keys)).target_fullname == "clients.id"
    assert next(iter(projects.c.project_type_id.foreign_keys)).target_fullname == "project_types.id"
    assert next(iter(template_sections.c.work_classification_id.foreign_keys)).target_fullname == "work_classifications.id"
    assert parishes.c.official_code.unique is True
    assert any(
        constraint.name == "uq_parish_canton_name_official_code"
        and {column.name for column in constraint.columns}
        == {"canton_id", "name", "official_code"}
        for constraint in parishes.constraints
    )
    area_type = projects.c.approx_area.type
    assert isinstance(area_type, Numeric)
    assert (area_type.precision, area_type.scale) == (18, 6)


def test_money_columns_use_bigint():
    for table_name, column_name in [
        ("resource_prices", "amount_cents"),
        ("apu_components", "unit_price_cents"),
        ("apu_components", "subtotal_cents"),
        ("budget_items", "unit_price_cents"),
        ("budget_items", "subtotal_cents"),
        ("budgets", "total_cents"),
    ]:
        column = Base.metadata.tables[table_name].c[column_name]
        assert isinstance(column.type, BigInteger), f"{table_name}.{column_name}"


def test_technical_values_use_numeric_18_6():
    for table_name, column_name in [
        ("apu_components", "consumption_coefficient"),
        ("apu_components", "waste_rate"),
        ("budget_items", "quantity"),
        ("quantity_measurements", "value"),
    ]:
        column_type = Base.metadata.tables[table_name].c[column_name].type
        assert isinstance(column_type, Numeric)
        assert column_type.precision == 18
        assert column_type.scale == 6


def test_published_aggregates_have_optimistic_versions():
    assert "row_version" in Base.metadata.tables["apu_versions"].c
    assert "row_version" in Base.metadata.tables["budgets"].c


def test_normalized_catalog_keys_replace_transitive_text_columns():
    project_columns = Base.metadata.tables["projects"].c
    price_columns = Base.metadata.tables["resource_prices"].c
    assert {"canton_id", "parish_id", "display_number"} <= set(project_columns.keys())
    assert not ({"country", "province", "canton", "parish"} & set(project_columns.keys()))
    assert {"canton_id", "parish_id"} <= set(price_columns.keys())
    assert not ({"country", "province", "canton", "parish"} & set(price_columns.keys()))
    assert "work_classification_id" in Base.metadata.tables["apus"].c
    assert "work_classification_id" in Base.metadata.tables["budget_sections"].c


def test_model_classification_constraints_match_the_official_catalog():
    for table_name, constraint_name in [
        ("apus", "ck_apus_classification"),
        ("budget_sections", "ck_budget_sections_classification"),
    ]:
        constraints = {
            constraint.name: str(constraint.sqltext)
            for constraint in Base.metadata.tables[table_name].constraints
            if constraint.name == constraint_name
        }
        assert constraints == {constraint_name: CLASSIFICATION_CHECK}


def test_apu_scope_project_constraint_rejects_invalid_orm_and_sql_rows(session):
    unit = Unit(code="scope-check", name="Unidad", symbol="u", dimension="count")
    session.add(unit)
    session.commit()

    session.add(
        Apu(
            code="APU-INVALID-SCOPE",
            name="APU inv\u00e1lido",
            output_unit_id=unit.id,
            scope="general",
            project_id=uuid4(),
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    valid = Apu(
        code="APU-VALID-SCOPE",
        name="APU v\u00e1lido",
        output_unit_id=unit.id,
        scope="general",
    )
    session.add(valid)
    session.commit()

    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE apus SET scope = 'project'"))
    session.rollback()


def test_library_migration_creates_and_drops_the_schema(tmp_path):
    database_path = tmp_path / "migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    inspector = inspect(engine)
    assert EXPECTED_TABLES <= set(inspector.get_table_names())
    for table_name, expected_columns in EXPECTED_LIBRARY_COLUMNS.items():
        actual_columns = {column["name"] for column in inspector.get_columns(table_name)}
        assert expected_columns <= actual_columns
    apu_columns = {column["name"]: column for column in inspector.get_columns("apus")}
    assert apu_columns["classification"]["default"] is None
    scope_checks = {
        constraint["name"]: constraint["sqltext"]
        for constraint in inspector.get_check_constraints("apus")
        if constraint["name"] == "ck_apus_scope_project"
    }
    assert scope_checks == {"ck_apus_scope_project": SCOPE_PROJECT_CHECK}
    bridge_columns = {
        column["name"] for column in inspector.get_columns("project_document_tags")
    }
    bridge_foreign_keys = {
        tuple(foreign_key["constrained_columns"])
        for foreign_key in inspector.get_foreign_keys("project_document_tags")
    }
    assert "project_id" in bridge_columns
    assert bridge_foreign_keys == {
        ("document_id", "project_id"),
        ("tag_id", "project_id"),
    }

    command.downgrade(config, "base")
    assert not (EXPECTED_TABLES & set(inspect(engine).get_table_names()))
    engine.dispose()


def test_scope_project_constraint_is_applied_by_successor_migration(tmp_path):
    database_path = tmp_path / "scope-project-migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "0002")
    engine = create_engine(database_url)
    before_head = {
        constraint["name"]: constraint["sqltext"]
        for constraint in inspect(engine).get_check_constraints("apus")
        if constraint["name"] == "ck_apus_scope_project"
    }
    assert before_head == {}

    command.upgrade(config, "head")
    after_head = {
        constraint["name"]: constraint["sqltext"]
        for constraint in inspect(engine).get_check_constraints("apus")
        if constraint["name"] == "ck_apus_scope_project"
    }
    assert after_head == {"ck_apus_scope_project": SCOPE_PROJECT_CHECK}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0011"

    command.upgrade(config, "head")
    final_checks = {
        constraint["name"]: constraint["sqltext"]
        for constraint in inspect(engine).get_check_constraints("apus")
        if constraint["name"] == "ck_apus_scope_project"
    }
    assert final_checks == {"ck_apus_scope_project": SCOPE_PROJECT_CHECK}
    engine.dispose()


def test_library_migration_backfills_prices_and_input_quantities(tmp_path):
    database_path = tmp_path / "backfill.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "0001")

    unit_id, apu_id, version_id, budget_id = (str(uuid4()) for _ in range(4))
    equipment_id, material_id, equipment_price_id, material_price_id = (
        str(uuid4()) for _ in range(4)
    )
    equipment_component_id, material_component_id, section_id = (
        str(uuid4()) for _ in range(3)
    )
    now = datetime.now(timezone.utc).isoformat()

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO units (id, code, name, symbol, dimension, display_precision, "
                "created_at, updated_at) VALUES (:id, 'h', 'Hora', 'h', 'time', 3, :now, :now)"
            ),
            {"id": unit_id, "now": now},
        )
        for resource_id, price_id, category in [
            (equipment_id, equipment_price_id, "equipment"),
            (material_id, material_price_id, "material"),
        ]:
            connection.execute(
                text(
                    "INSERT INTO resources (id, code, name, category, unit_id, created_at, updated_at) "
                    "VALUES (:id, :code, :name, :category, :unit_id, :now, :now)"
                ),
                {
                    "id": resource_id,
                    "code": f"{category}-1",
                    "name": category,
                    "category": category,
                    "unit_id": unit_id,
                    "now": now,
                },
            )
            connection.execute(
                text(
                    "INSERT INTO resource_prices (id, resource_id, amount_cents, source, country, "
                    "captured_at, valid_from, tax_included, created_at, updated_at) "
                    "VALUES (:id, :resource_id, 100, 'seed', 'Ecuador', :today, :today, 0, :now, :now)"
                ),
                {"id": price_id, "resource_id": resource_id, "today": date.today().isoformat(), "now": now},
            )
        connection.execute(
            text(
                "INSERT INTO apus (id, code, name, output_unit_id, status, created_at, updated_at) "
                "VALUES (:id, 'XLS-APU-1', 'Legacy APU', :unit_id, 'published', :now, :now)"
            ),
            {"id": apu_id, "unit_id": unit_id, "now": now},
        )
        connection.execute(
            text(
                "INSERT INTO apu_versions (id, apu_id, version_number, status, base_date, "
                "direct_cost_cents, created_at, updated_at, row_version) "
                "VALUES (:id, :apu_id, 1, 'published', :today, 1234, :now, :now, 1)"
            ),
            {"id": version_id, "apu_id": apu_id, "today": date.today().isoformat(), "now": now},
        )
        for component_id, resource_id, price_id, coefficient, performance, subtotal in [
            (equipment_component_id, equipment_id, equipment_price_id, "2.000000", "0.500000", 900),
            (material_component_id, material_id, material_price_id, "3.000000", None, 334),
        ]:
            connection.execute(
                text(
                    "INSERT INTO apu_components (id, apu_version_id, resource_id, resource_price_id, "
                    "consumption_coefficient, waste_rate, performance, sort_order, unit_price_cents, "
                    "subtotal_cents, created_at, updated_at) VALUES "
                    "(:id, :version_id, :resource_id, :price_id, :coefficient, 0, :performance, 0, "
                    "100, :subtotal, :now, :now)"
                ),
                {
                    "id": component_id,
                    "version_id": version_id,
                    "resource_id": resource_id,
                    "price_id": price_id,
                    "coefficient": coefficient,
                    "performance": performance,
                    "subtotal": subtotal,
                    "now": now,
                },
            )
        connection.execute(
            text(
                "INSERT INTO budgets (id, project_id, code, name, revision_number, base_date, status, "
                "direct_total_cents, adjustment_total_cents, total_cents, created_at, updated_at, row_version) "
                "VALUES (:id, :project_id, 'XLS-BUDGET', 'Legacy budget', 1, :today, 'published', "
                "0, 0, 0, :now, :now, 1)"
            ),
            {"id": budget_id, "project_id": str(uuid4()), "today": date.today().isoformat(), "now": now},
        )
        connection.execute(
            text(
                "INSERT INTO budget_sections (id, budget_id, code, name, sort_order, created_at, updated_at) "
                "VALUES (:id, :budget_id, 'XLS-1', 'Legacy section', 1, :now, :now)"
            ),
            {"id": section_id, "budget_id": budget_id, "now": now},
        )

    command.upgrade(config, "head")
    with engine.connect() as connection:
        apu = connection.execute(
            text("SELECT scope, classification FROM apus WHERE id = :id"), {"id": apu_id}
        ).one()
        version = connection.execute(
            text(
                "SELECT indirect_rate, other_indirect_cents, unit_price_cents "
                "FROM apu_versions WHERE id = :id"
            ),
            {"id": version_id},
        ).one()
        components = {
            row["id"]: row
            for row in connection.execute(
                text("SELECT id, input_quantity, subtotal_cents FROM apu_components")
            ).mappings()
        }
        section = connection.execute(
            text("SELECT classification FROM budget_sections WHERE id = :id"), {"id": section_id}
        ).one()

    assert apu == ("general", None)
    assert Decimal(str(version.indirect_rate)) == Decimal("0")
    assert version.other_indirect_cents == 0
    assert version.unit_price_cents == 1234
    assert Decimal(str(components[equipment_component_id]["input_quantity"])) == Decimal("4")
    assert Decimal(str(components[material_component_id]["input_quantity"])) == Decimal("3")
    assert components[equipment_component_id]["subtotal_cents"] == 900
    assert components[material_component_id]["subtotal_cents"] == 334
    assert section.classification is None
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(text("UPDATE apus SET scope = 'project' WHERE id = :id"), {"id": apu_id})
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE apus SET classification = 'invalid' WHERE id = :id"),
                {"id": apu_id},
            )
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE budget_sections SET classification = 'invalid' WHERE id = :id"),
                {"id": section_id},
            )
    engine.dispose()
