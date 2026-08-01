from alembic import command
from alembic.config import Config
from sqlalchemy import BigInteger, Numeric, create_engine, inspect

from app.core.models import Base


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
}


def test_model_registry_contains_all_domain_tables():
    assert EXPECTED_TABLES <= set(Base.metadata.tables)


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


def test_initial_migration_creates_and_drops_the_schema(tmp_path):
    database_path = tmp_path / "migration.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())

    command.downgrade(config, "base")
    assert not (EXPECTED_TABLES & set(inspect(engine).get_table_names()))
    engine.dispose()
