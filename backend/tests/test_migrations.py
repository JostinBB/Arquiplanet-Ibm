from datetime import date, datetime
from decimal import Decimal
import importlib
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.apus.models import Apu, ApuVersion
from app.budgets.models import Budget, BudgetSection
from app.resources.models import ResourcePrice


def test_fk_replacement_uses_the_constraint_name_stored_by_postgresql():
    migration = importlib.import_module(
        "migrations.versions.0005_normalize_locations_and_cascades"
    )
    foreign_keys = [
        {
            "name": "budgets_project_id_fkey",
            "constrained_columns": ["project_id"],
            "referred_table": "projects",
        }
    ]

    assert migration._find_foreign_key_name(
        foreign_keys, "budgets", "project_id", "projects"
    ) == "budgets_project_id_fkey"


def test_fk_replacement_names_an_unnamed_sqlite_constraint():
    migration = importlib.import_module(
        "migrations.versions.0005_normalize_locations_and_cascades"
    )
    foreign_keys = [
        {
            "name": None,
            "constrained_columns": ["project_id"],
            "referred_table": "projects",
        }
    ]

    assert migration._find_foreign_key_name(
        foreign_keys, "budgets", "project_id", "projects"
    ) == "fk_budgets_project_id_projects"


def _alembic_config(database_path: Path) -> Config:
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


def _insert_legacy_demo_graph(database_path: Path) -> dict[str, UUID]:
    ids = {name: UUID(int=index) for index, name in enumerate(
        ("unit", "project", "apu", "version", "budget", "section", "item", "resource", "price", "component"),
        start=1,
    )}
    stored = {name: value.hex for name, value in ids.items()}
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    metadata = MetaData()
    metadata.reflect(bind=engine)
    now = datetime(2026, 7, 31)
    with engine.begin() as connection:
        connection.execute(metadata.tables["units"].insert(), {
            "id": stored["unit"], "code": "m3", "name": "Metro cubico", "symbol": "m3",
            "dimension": "volume", "display_precision": 3, "created_at": now,
            "updated_at": now, "archived_at": None,
        })
        connection.execute(metadata.tables["projects"].insert(), {
            "id": stored["project"], "code": "PRJ-001", "name": "Demo legacy",
            "description": None, "country": "Ecuador", "province": "Azuay", "canton": "Cuenca",
            "parish": None, "address": None, "currency": "USD", "base_date": date(2026, 7, 31),
            "default_indirect_rate": Decimal("0.120000"), "default_tax_rate": Decimal("0.130000"),
            "status": "draft", "created_at": now, "updated_at": now, "archived_at": None,
        })
        connection.execute(metadata.tables["apus"].insert(), {
            "id": stored["apu"], "code": "APU-001", "name": "Hormigon simple",
            "description": "Demo", "output_unit_id": stored["unit"], "status": "published",
            "created_at": now, "updated_at": now, "archived_at": None,
        })
        connection.execute(metadata.tables["apu_versions"].insert(), {
            "id": stored["version"], "apu_id": stored["apu"], "version_number": 1,
            "status": "published", "base_date": date(2026, 7, 31), "direct_cost_cents": 1000,
            "notes": None, "change_reason": "Demo", "published_at": now, "created_at": now,
            "updated_at": now, "row_version": 2,
        })
        connection.execute(metadata.tables["resources"].insert(), {
            "id": stored["resource"], "code": "MAT-001", "name": "Material demo",
            "category": "material", "unit_id": stored["unit"], "description": None,
            "classification_code": None, "created_at": now, "updated_at": now, "archived_at": None,
        })
        connection.execute(metadata.tables["resource_prices"].insert(), {
            "id": stored["price"], "resource_id": stored["resource"], "amount_cents": 1000,
            "source": "Demo", "supplier": None, "country": "Ecuador", "province": "Azuay",
            "canton": "Cuenca", "parish": None, "captured_at": date(2026, 7, 31),
            "valid_from": date(2026, 7, 31), "valid_to": None, "tax_included": False,
            "tax_rate": None, "notes": None, "created_at": now, "updated_at": now,
        })
        connection.execute(metadata.tables["apu_components"].insert(), {
            "id": stored["component"], "apu_version_id": stored["version"],
            "resource_id": stored["resource"], "resource_price_id": stored["price"],
            "consumption_coefficient": Decimal("1.000000"), "waste_rate": Decimal("0.000000"),
            "performance": None, "sort_order": 1, "unit_price_cents": 1000,
            "subtotal_cents": 1000, "created_at": now, "updated_at": now,
        })
        connection.execute(metadata.tables["budgets"].insert(), {
            "id": stored["budget"], "project_id": stored["project"], "code": "PRES-001",
            "name": "Presupuesto demo", "revision_number": 1, "previous_budget_id": None,
            "base_date": date(2026, 7, 31), "status": "published", "direct_total_cents": 2500,
            "adjustment_total_cents": 300, "total_cents": 2800, "published_at": now,
            "created_at": now, "updated_at": now, "archived_at": None, "row_version": 2,
        })
        connection.execute(metadata.tables["budget_sections"].insert(), {
            "id": stored["section"], "budget_id": stored["budget"], "parent_id": None, "code": "01",
            "name": "CIMENTACION", "sort_order": 1, "created_at": now, "updated_at": now,
        })
        connection.execute(metadata.tables["budget_items"].insert(), {
            "id": stored["item"], "section_id": stored["section"], "code": "01.001",
            "description": "Hormigon simple", "quantity": Decimal("2.500000"),
            "unit_id": stored["unit"], "apu_version_id": stored["version"], "unit_price_cents": 1000,
            "subtotal_cents": 2500, "sort_order": 1, "created_at": now, "updated_at": now,
        })
    engine.dispose()
    return ids


def test_upgrade_repairs_only_known_demo_graph_and_adds_apu_scope_indexes(tmp_path):
    database_path = tmp_path / "legacy.db"
    config = _alembic_config(database_path)
    command.upgrade(config, "0001")
    ids = _insert_legacy_demo_graph(database_path)

    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with Session(engine) as session:
        apu = session.get(Apu, ids["apu"])
        section = session.get(BudgetSection, ids["section"])
        version = session.get(ApuVersion, ids["version"])
        budget = session.get(Budget, ids["budget"])
        price = session.get(ResourcePrice, ids["price"])
        assert apu.code == "APU-001"
        assert apu.classification == "cimentacion"
        assert section.code == "01"
        assert section.classification == "cimentacion"
        assert version.direct_cost_cents == 1000
        assert version.unit_price_cents == 1000
        assert price.amount_cents == 1000
        assert budget.direct_total_cents == 2500
        assert budget.total_cents == 2800
    assert {index["name"] for index in inspect(engine).get_indexes("apus")} >= {
        "ix_apus_project_id", "ix_apus_source_apu_id",
    }
    engine.dispose()

    command.downgrade(config, "0003")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    assert {index["name"] for index in inspect(engine).get_indexes("apus")} & {
        "ix_apus_project_id", "ix_apus_source_apu_id",
    } == set()
    metadata = MetaData()
    metadata.reflect(bind=engine)
    with engine.connect() as connection:
        assert connection.execute(
            select(metadata.tables["apus"].c.classification).where(
                metadata.tables["apus"].c.id == ids["apu"].hex
            )
        ).scalar_one() == "cimentacion"
        assert connection.execute(
            select(metadata.tables["budget_sections"].c.classification).where(
                metadata.tables["budget_sections"].c.id == ids["section"].hex
            )
        ).scalar_one() == "cimentacion"
    engine.dispose()


def test_head_is_project_document_vault_revision_0010(tmp_path):
    database_path = tmp_path / "normalized-head.db"
    config = _alembic_config(database_path)

    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert {"countries", "provinces", "cantons", "parishes", "work_classifications"} <= set(
        inspector.get_table_names()
    )
    assert {"warehouses", "warehouse_projects", "inventory_documents", "inventory_movements"} <= set(
        inspector.get_table_names()
    )
    assert {
        "work_calendars",
        "work_calendar_weekdays",
        "work_calendar_exceptions",
        "schedules",
        "schedule_activities",
        "schedule_activity_budget_items",
        "schedule_dependencies",
        "schedule_baselines",
        "schedule_baseline_activities",
        "schedule_progress_entries",
        "schedule_constraints",
        "weekly_plans",
        "weekly_commitments",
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
    } <= set(inspector.get_table_names())
    assert "uq_warehouses_canton_name_without_parish" in {
        index["name"] for index in inspector.get_indexes("warehouses")
    }
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0010"
    project_columns = {column["name"] for column in inspector.get_columns("projects")}
    assert {
        "canton_id",
        "parish_id",
        "display_number",
        "client_id",
        "responsible_name",
        "project_type_id",
        "approx_area",
        "floor_count",
        "tentative_start_date",
    } <= project_columns
    assert not ({"country", "province", "canton", "parish"} & project_columns)

    parish_columns = {column["name"] for column in inspector.get_columns("parishes")}
    assert {"official_code", "source_release_id", "is_active", "search_name", "parish_type"} <= parish_columns

    def ondelete(table: str, column: str) -> str | None:
        foreign_key = next(
            item for item in inspector.get_foreign_keys(table) if item["constrained_columns"] == [column]
        )
        return foreign_key.get("options", {}).get("ondelete")

    assert ondelete("budgets", "project_id") == "CASCADE"
    assert ondelete("apus", "project_id") == "CASCADE"
    assert ondelete("apus", "source_apu_id") == "SET NULL"
    assert ondelete("apu_versions", "apu_id") == "CASCADE"
    assert ondelete("apu_components", "apu_version_id") == "CASCADE"
    assert ondelete("budget_sections", "budget_id") == "CASCADE"
    assert ondelete("budget_items", "section_id") == "CASCADE"
    assert ondelete("budget_adjustments", "budget_id") == "CASCADE"
    assert ondelete("resource_prices", "resource_id") == "CASCADE"
    assert ondelete("quantity_measurements", "project_id") == "CASCADE"
    assert ondelete("inventory_documents", "project_id") == "SET NULL"
    assert ondelete("inventory_movements", "document_id") == "CASCADE"
    assert ondelete("inventory_movements", "warehouse_id") == "RESTRICT"
    assert ondelete("inventory_movements", "resource_id") == "RESTRICT"
    assert ondelete("inventory_movements", "budget_item_id") == "SET NULL"
    engine.dispose()


def test_schedule_migration_upgrades_and_downgrades_from_0006(tmp_path):
    database_path = tmp_path / "schedule.db"
    config = _alembic_config(database_path)
    command.upgrade(config, "0006")

    command.upgrade(config, "0007")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert {
        "work_calendars",
        "schedules",
        "schedule_activities",
        "schedule_dependencies",
        "schedule_baselines",
        "schedule_progress_entries",
        "weekly_plans",
        "weekly_commitments",
    } <= set(inspector.get_table_names())

    def ondelete(table: str, column: str) -> str | None:
        foreign_key = next(
            item
            for item in inspector.get_foreign_keys(table)
            if item["constrained_columns"] == [column]
        )
        return foreign_key.get("options", {}).get("ondelete")

    assert ondelete("schedules", "budget_id") == "CASCADE"
    assert ondelete("schedules", "work_calendar_id") == "CASCADE"
    assert ondelete("schedule_activities", "schedule_id") == "CASCADE"
    assert ondelete("schedule_activity_budget_items", "budget_item_id") == "CASCADE"
    assert ondelete("schedule_baselines", "schedule_id") == "CASCADE"
    assert ondelete("schedule_progress_entries", "activity_id") == "CASCADE"
    assert ondelete("weekly_commitments", "activity_id") == "CASCADE"
    assert ("activity_id",) not in {
        tuple(item["constrained_columns"])
        for item in inspector.get_foreign_keys("schedule_baseline_activities")
    }
    assert "ix_schedule_activity_budget_items_budget_item_id" in {
        item["name"]
        for item in inspector.get_indexes("schedule_activity_budget_items")
    }
    engine.dispose()


def test_execution_migration_upgrades_and_downgrades_from_0007(tmp_path):
    database_path = tmp_path / "execution.db"
    config = _alembic_config(database_path)
    command.upgrade(config, "0007")

    command.upgrade(config, "0008")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert {
        "daily_reports",
        "daily_activity_entries",
        "execution_cost_entries",
    } <= set(inspector.get_table_names())
    activity_columns = {
        column["name"] for column in inspector.get_columns("schedule_activities")
    }
    assert "work_calendar_id" in activity_columns
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "0008"
    engine.dispose()

    command.downgrade(config, "0007")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert not (
        {"daily_reports", "daily_activity_entries", "execution_cost_entries"}
        & set(inspector.get_table_names())
    )
    assert "work_calendar_id" not in {
        column["name"] for column in inspector.get_columns("schedule_activities")
    }
    engine.dispose()

    command.downgrade(config, "0006")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert not ({"work_calendars", "schedules", "schedule_activities"} & set(
        inspector.get_table_names()
    ))
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006"
    engine.dispose()


def test_inventory_migration_upgrades_and_downgrades_from_0005(tmp_path):
    database_path = tmp_path / "inventory.db"
    config = _alembic_config(database_path)
    command.upgrade(config, "0005")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    metadata = MetaData()
    metadata.reflect(bind=engine)
    now = datetime(2026, 8, 4)
    unit_id = UUID(int=101).hex
    resources = [
        ("MAT-001", "material"),
        ("MO-001", "labor"),
        ("TR-001", "transport"),
        ("EQ-001", "equipment"),
        ("AUX-001", "auxiliary"),
    ]
    with engine.begin() as connection:
        connection.execute(metadata.tables["units"].insert(), {
            "id": unit_id, "code": "u", "name": "Unidad", "symbol": "u",
            "dimension": "count", "display_precision": 0, "created_at": now,
            "updated_at": now, "archived_at": None,
        })
        connection.execute(metadata.tables["resources"].insert(), [
            {
                "id": UUID(int=102 + number).hex,
                "display_number": number,
                "code": code,
                "name": code,
                "category": category,
                "unit_id": unit_id,
                "description": None,
                "classification_code": None,
                "created_at": now,
                "updated_at": now,
                "archived_at": None,
            }
            for number, (code, category) in enumerate(resources, start=1)
        ])
    engine.dispose()

    command.upgrade(config, "0006")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert {"warehouses", "warehouse_projects", "inventory_documents", "inventory_movements"} <= set(
        inspector.get_table_names()
    )
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006"
        policies = dict(connection.execute(text("SELECT code, inventory_policy FROM resources")).all())
    assert policies == {
        "MAT-001": "stockable",
        "MO-001": "non_stock",
        "TR-001": "non_stock",
        "EQ-001": "non_stock",
        "AUX-001": "stockable",
    }
    engine.dispose()

    command.downgrade(config, "0005")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    inspector = inspect(engine)
    assert not ({"warehouses", "warehouse_projects", "inventory_documents", "inventory_movements"} & set(
        inspector.get_table_names()
    ))
    assert "inventory_policy" not in {column["name"] for column in inspector.get_columns("resources")}
    engine.dispose()
