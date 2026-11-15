"""normalize locations and add human display numbers

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-02 00:00:00.000000
"""
from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, UUID, uuid5

from alembic import op
import sqlalchemy as sa


revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


AZUAY_CANTONS = (
    "Cuenca",
    "Camilo Ponce Enríquez",
    "Chordeleg",
    "El Pan",
    "Girón",
    "Guachapala",
    "Gualaceo",
    "Nabón",
    "Oña",
    "Paute",
    "Pucará",
    "San Fernando",
    "Santa Isabel",
    "Sevilla de Oro",
    "Sígsig",
)

CLASSIFICATIONS = (
    ("preliminares", "OBRAS PRELIMINARES"),
    ("drenes_subdrenes", "DRENES Y SUBDRENES"),
    ("hidrosanitarias", "OBRAS HIDROSANITARIAS"),
    ("cimentacion", "CIMENTACIÓN"),
    ("estructura_metalica", "ESTRUCTURA METÁLICA"),
    ("mamposteria", "MAMPOSTERÍA"),
    ("acabados", "ACABADOS"),
    ("electrico", "SISTEMA ELÉCTRICO"),
    ("exteriores", "EXTERIORES"),
)

FK_NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}

PROJECT_OWNERSHIP_FOREIGN_KEYS = (
    ("budgets", "project_id", "projects", "CASCADE"),
    ("apus", "project_id", "projects", "CASCADE"),
    ("apus", "source_apu_id", "apus", "SET NULL"),
    ("apu_versions", "apu_id", "apus", "CASCADE"),
    ("apu_components", "apu_version_id", "apu_versions", "CASCADE"),
    ("budget_sections", "budget_id", "budgets", "CASCADE"),
    ("budget_sections", "parent_id", "budget_sections", "CASCADE"),
    ("budget_items", "section_id", "budget_sections", "CASCADE"),
    ("budget_adjustments", "budget_id", "budgets", "CASCADE"),
    ("resource_prices", "resource_id", "resources", "CASCADE"),
    ("quantity_measurements", "project_id", "projects", "CASCADE"),
)


def _find_foreign_key_name(
    foreign_keys: list[dict[str, object]],
    table_name: str,
    column_name: str,
    referred_table: str,
) -> str:
    expected_name = f"fk_{table_name}_{column_name}_{referred_table}"
    matching = [
        foreign_key
        for foreign_key in foreign_keys
        if foreign_key.get("constrained_columns") == [column_name]
        and foreign_key.get("referred_table") == referred_table
    ]
    if len(matching) != 1:
        raise RuntimeError(
            f"Expected one foreign key for {table_name}.{column_name} -> {referred_table}.id"
        )
    return str(matching[0].get("name") or expected_name)


def _replace_foreign_key(
    table_name: str,
    column_name: str,
    referred_table: str,
    ondelete: str | None,
) -> None:
    desired_name = f"fk_{table_name}_{column_name}_{referred_table}"
    constraint_name = _find_foreign_key_name(
        sa.inspect(op.get_bind()).get_foreign_keys(table_name),
        table_name,
        column_name,
        referred_table,
    )
    with op.batch_alter_table(table_name, naming_convention=FK_NAMING_CONVENTION) as batch:
        batch.drop_constraint(constraint_name, type_="foreignkey")
        batch.create_foreign_key(
            desired_name,
            referred_table,
            [column_name],
            ["id"],
            ondelete=ondelete,
        )


def _id(path: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:{path.casefold()}")


def _text(value: str | None, fallback: str) -> str:
    normalized = (value or "").strip()
    return normalized or fallback


def upgrade() -> None:
    now = datetime.now(timezone.utc)
    op.create_table(
        "countries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("iso_code", sa.String(2), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("iso_code"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_countries_iso_code", "countries", ["iso_code"])
    op.create_table(
        "provinces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("country_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["country_id"], ["countries.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("country_id", "name", name="uq_province_country_name"),
    )
    op.create_index("ix_provinces_country_id", "provinces", ["country_id"])
    op.create_index("ix_provinces_name", "provinces", ["name"])
    op.create_table(
        "cantons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("province_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["province_id"], ["provinces.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("province_id", "name", name="uq_canton_province_name"),
    )
    op.create_index("ix_cantons_province_id", "cantons", ["province_id"])
    op.create_index("ix_cantons_name", "cantons", ["name"])
    op.create_table(
        "parishes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("canton_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["canton_id"], ["cantons.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canton_id", "name", name="uq_parish_canton_name"),
    )
    op.create_index("ix_parishes_canton_id", "parishes", ["canton_id"])
    op.create_index("ix_parishes_name", "parishes", ["name"])
    op.create_table(
        "work_classifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("sort_order"),
    )
    op.create_index("ix_work_classifications_key", "work_classifications", ["key"])

    bind = op.get_bind()
    country_rows: dict[tuple[str], UUID] = {}
    province_rows: dict[tuple[str, str], UUID] = {}
    canton_rows: dict[tuple[str, str, str], UUID] = {}
    parish_rows: dict[tuple[str, str, str, str], UUID] = {}

    def ensure_country(country_name: str) -> UUID:
        key = (country_name.casefold(),)
        if key not in country_rows:
            value = _id(f"country:{country_name}")
            iso = "EC" if country_name.casefold() == "ecuador" else f"X{len(country_rows):01d}"[-2:]
            bind.execute(
                sa.text("INSERT INTO countries (id, iso_code, name, created_at, updated_at) VALUES (:id, :iso, :name, :now, :now)"),
                {"id": value.hex, "iso": iso, "name": country_name, "now": now},
            )
            country_rows[key] = value
        return country_rows[key]

    def ensure_province(country_name: str, province_name: str) -> UUID:
        key = (country_name.casefold(), province_name.casefold())
        if key not in province_rows:
            country_id = ensure_country(country_name)
            value = _id(f"province:{country_name}:{province_name}")
            bind.execute(
                sa.text("INSERT INTO provinces (id, country_id, name, created_at, updated_at) VALUES (:id, :country_id, :name, :now, :now)"),
                {"id": value.hex, "country_id": country_id.hex, "name": province_name, "now": now},
            )
            province_rows[key] = value
        return province_rows[key]

    def ensure_canton(country_name: str, province_name: str, canton_name: str) -> UUID:
        key = (country_name.casefold(), province_name.casefold(), canton_name.casefold())
        if key not in canton_rows:
            province_id = ensure_province(country_name, province_name)
            value = _id(f"canton:{country_name}:{province_name}:{canton_name}")
            bind.execute(
                sa.text("INSERT INTO cantons (id, province_id, name, created_at, updated_at) VALUES (:id, :province_id, :name, :now, :now)"),
                {"id": value.hex, "province_id": province_id.hex, "name": canton_name, "now": now},
            )
            canton_rows[key] = value
        return canton_rows[key]

    def ensure_parish(country_name: str, province_name: str, canton_name: str, parish_name: str) -> UUID:
        key = (
            country_name.casefold(), province_name.casefold(), canton_name.casefold(), parish_name.casefold()
        )
        if key not in parish_rows:
            canton_id = ensure_canton(country_name, province_name, canton_name)
            value = _id(f"parish:{country_name}:{province_name}:{canton_name}:{parish_name}")
            bind.execute(
                sa.text("INSERT INTO parishes (id, canton_id, name, created_at, updated_at) VALUES (:id, :canton_id, :name, :now, :now)"),
                {"id": value.hex, "canton_id": canton_id.hex, "name": parish_name, "now": now},
            )
            parish_rows[key] = value
        return parish_rows[key]

    ensure_province("Ecuador", "Azuay")
    for canton_name in AZUAY_CANTONS:
        ensure_canton("Ecuador", "Azuay", canton_name)
    classification_ids: dict[str, UUID] = {}
    for order, (key, name) in enumerate(CLASSIFICATIONS, start=1):
        value = _id(f"classification:{key}")
        bind.execute(
            sa.text(
                "INSERT INTO work_classifications (id, key, name, sort_order, created_at, updated_at) "
                "VALUES (:id, :key, :name, :sort_order, :now, :now)"
            ),
            {"id": value.hex, "key": key, "name": name, "sort_order": order, "now": now},
        )
        classification_ids[key] = value

    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("display_number", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("canton_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("parish_id", sa.Uuid(), nullable=True))
    with op.batch_alter_table("resources") as batch:
        batch.add_column(sa.Column("display_number", sa.Integer(), nullable=True))
    with op.batch_alter_table("resource_prices") as batch:
        batch.add_column(sa.Column("country_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("province_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("canton_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("parish_id", sa.Uuid(), nullable=True))
    with op.batch_alter_table("apus") as batch:
        batch.add_column(sa.Column("display_number", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("work_classification_id", sa.Uuid(), nullable=True))
    with op.batch_alter_table("budgets") as batch:
        batch.add_column(sa.Column("display_number", sa.Integer(), nullable=True))
    with op.batch_alter_table("budget_sections") as batch:
        batch.add_column(sa.Column("work_classification_id", sa.Uuid(), nullable=True))

    projects = bind.execute(sa.text("SELECT id, country, province, canton, parish FROM projects ORDER BY created_at, id")).mappings()
    for number, row in enumerate(projects, start=1):
        country = _text(row["country"], "Ecuador")
        province = _text(row["province"], "Azuay")
        canton = _text(row["canton"], "Cuenca")
        canton_id = ensure_canton(country, province, canton)
        parish_id = ensure_parish(country, province, canton, row["parish"]) if row["parish"] else None
        bind.execute(
            sa.text("UPDATE projects SET display_number=:number, canton_id=:canton_id, parish_id=:parish_id WHERE id=:id"),
            {"number": number, "canton_id": canton_id.hex, "parish_id": parish_id.hex if parish_id else None, "id": row["id"]},
        )

    for table_name in ("resources", "apus"):
        rows = bind.execute(sa.text(f"SELECT id FROM {table_name} ORDER BY created_at, id")).mappings()
        for number, row in enumerate(rows, start=1):
            bind.execute(sa.text(f"UPDATE {table_name} SET display_number=:number WHERE id=:id"), {"number": number, "id": row["id"]})
    budget_rows = bind.execute(sa.text("SELECT id, project_id, code FROM budgets ORDER BY project_id, created_at, id")).mappings()
    budget_numbers: dict[tuple[object, str], int] = {}
    next_by_project: dict[object, int] = {}
    for row in budget_rows:
        logical = (row["project_id"], row["code"])
        if logical not in budget_numbers:
            next_by_project[row["project_id"]] = next_by_project.get(row["project_id"], 0) + 1
            budget_numbers[logical] = next_by_project[row["project_id"]]
        bind.execute(sa.text("UPDATE budgets SET display_number=:number WHERE id=:id"), {"number": budget_numbers[logical], "id": row["id"]})

    prices = bind.execute(sa.text("SELECT id, country, province, canton, parish FROM resource_prices")).mappings()
    for row in prices:
        country = _text(row["country"], "Ecuador")
        province = (row["province"] or "").strip()
        canton = (row["canton"] or "").strip()
        parish = (row["parish"] or "").strip()
        values = {"country_id": None, "province_id": None, "canton_id": None, "parish_id": None}
        if parish:
            values["parish_id"] = ensure_parish(country, province or "Azuay", canton or "Cuenca", parish).hex
        elif canton:
            values["canton_id"] = ensure_canton(country, province or "Azuay", canton).hex
        elif province:
            values["province_id"] = ensure_province(country, province).hex
        else:
            values["country_id"] = ensure_country(country).hex
        bind.execute(
            sa.text(
                "UPDATE resource_prices SET country_id=:country_id, province_id=:province_id, "
                "canton_id=:canton_id, parish_id=:parish_id WHERE id=:id"
            ), {**values, "id": row["id"]}
        )

    for table_name in ("apus", "budget_sections"):
        rows = bind.execute(sa.text(f"SELECT id, classification FROM {table_name} WHERE classification IS NOT NULL")).mappings()
        for row in rows:
            classification_id = classification_ids.get(row["classification"])
            if classification_id:
                bind.execute(
                    sa.text(f"UPDATE {table_name} SET work_classification_id=:classification_id WHERE id=:id"),
                    {"classification_id": classification_id.hex, "id": row["id"]},
                )

    with op.batch_alter_table("projects") as batch:
        batch.alter_column("display_number", nullable=False)
        batch.alter_column("canton_id", nullable=False)
        batch.create_foreign_key("fk_projects_canton_id", "cantons", ["canton_id"], ["id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_projects_parish_id", "parishes", ["parish_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_projects_display_number", ["display_number"])
        batch.create_index("ix_projects_canton_id", ["canton_id"])
        batch.create_index("ix_projects_parish_id", ["parish_id"])
        batch.drop_column("parish")
        batch.drop_column("canton")
        batch.drop_column("province")
        batch.drop_column("country")
    with op.batch_alter_table("resources") as batch:
        batch.alter_column("display_number", nullable=False)
        batch.create_index("ix_resources_display_number", ["display_number"])
    with op.batch_alter_table("resource_prices") as batch:
        for column, target in (("country_id", "countries"), ("province_id", "provinces"), ("canton_id", "cantons"), ("parish_id", "parishes")):
            batch.create_foreign_key(f"fk_resource_prices_{column}", target, [column], ["id"], ondelete="RESTRICT")
            batch.create_index(f"ix_resource_prices_{column}", [column])
        batch.drop_column("parish")
        batch.drop_column("canton")
        batch.drop_column("province")
        batch.drop_column("country")
    for table_name in ("apus", "budgets"):
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column("display_number", nullable=False)
            batch.create_index(f"ix_{table_name}_display_number", ["display_number"])
    with op.batch_alter_table("apus") as batch:
        batch.create_foreign_key("fk_apus_work_classification_id", "work_classifications", ["work_classification_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_apus_work_classification_id", ["work_classification_id"])
    with op.batch_alter_table("budget_sections") as batch:
        batch.create_foreign_key("fk_budget_sections_work_classification_id", "work_classifications", ["work_classification_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_budget_sections_work_classification_id", ["work_classification_id"])

    for table_name, column_name, referred_table, ondelete in PROJECT_OWNERSHIP_FOREIGN_KEYS:
        _replace_foreign_key(table_name, column_name, referred_table, ondelete)


def downgrade() -> None:
    bind = op.get_bind()
    for table_name, column_name, referred_table, _ondelete in reversed(PROJECT_OWNERSHIP_FOREIGN_KEYS):
        _replace_foreign_key(table_name, column_name, referred_table, None)

    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("country", sa.String(80), nullable=True))
        batch.add_column(sa.Column("province", sa.String(120), nullable=True))
        batch.add_column(sa.Column("canton", sa.String(120), nullable=True))
        batch.add_column(sa.Column("parish", sa.String(120), nullable=True))
    bind.execute(sa.text(
        "UPDATE projects SET "
        "canton=(SELECT name FROM cantons WHERE cantons.id=projects.canton_id), "
        "province=(SELECT provinces.name FROM cantons JOIN provinces ON provinces.id=cantons.province_id WHERE cantons.id=projects.canton_id), "
        "country=(SELECT countries.name FROM cantons JOIN provinces ON provinces.id=cantons.province_id JOIN countries ON countries.id=provinces.country_id WHERE cantons.id=projects.canton_id), "
        "parish=(SELECT name FROM parishes WHERE parishes.id=projects.parish_id)"
    ))
    with op.batch_alter_table("resource_prices") as batch:
        batch.add_column(sa.Column("country", sa.String(80), nullable=True))
        batch.add_column(sa.Column("province", sa.String(120), nullable=True))
        batch.add_column(sa.Column("canton", sa.String(120), nullable=True))
        batch.add_column(sa.Column("parish", sa.String(120), nullable=True))
    bind.execute(sa.text(
        "UPDATE resource_prices SET "
        "country=COALESCE((SELECT name FROM countries WHERE id=resource_prices.country_id), "
        "(SELECT countries.name FROM provinces JOIN countries ON countries.id=provinces.country_id WHERE provinces.id=resource_prices.province_id), "
        "(SELECT countries.name FROM cantons JOIN provinces ON provinces.id=cantons.province_id JOIN countries ON countries.id=provinces.country_id WHERE cantons.id=resource_prices.canton_id), 'Ecuador'), "
        "province=COALESCE((SELECT name FROM provinces WHERE id=resource_prices.province_id), "
        "(SELECT provinces.name FROM cantons JOIN provinces ON provinces.id=cantons.province_id WHERE cantons.id=resource_prices.canton_id)), "
        "canton=(SELECT name FROM cantons WHERE id=resource_prices.canton_id), "
        "parish=(SELECT name FROM parishes WHERE id=resource_prices.parish_id)"
    ))

    with op.batch_alter_table("budget_sections") as batch:
        batch.drop_index("ix_budget_sections_work_classification_id")
        batch.drop_constraint("fk_budget_sections_work_classification_id", type_="foreignkey")
        batch.drop_column("work_classification_id")
    with op.batch_alter_table("apus") as batch:
        batch.drop_index("ix_apus_work_classification_id")
        batch.drop_constraint("fk_apus_work_classification_id", type_="foreignkey")
        batch.drop_index("ix_apus_display_number")
        batch.drop_column("work_classification_id")
        batch.drop_column("display_number")
    with op.batch_alter_table("budgets") as batch:
        batch.drop_index("ix_budgets_display_number")
        batch.drop_column("display_number")
    with op.batch_alter_table("resources") as batch:
        batch.drop_index("ix_resources_display_number")
        batch.drop_column("display_number")
    with op.batch_alter_table("resource_prices") as batch:
        for column in ("country_id", "province_id", "canton_id", "parish_id"):
            batch.drop_index(f"ix_resource_prices_{column}")
            batch.drop_constraint(f"fk_resource_prices_{column}", type_="foreignkey")
            batch.drop_column(column)
        batch.alter_column("country", nullable=False)
    with op.batch_alter_table("projects") as batch:
        batch.drop_index("ix_projects_display_number")
        batch.drop_index("ix_projects_canton_id")
        batch.drop_index("ix_projects_parish_id")
        batch.drop_constraint("fk_projects_canton_id", type_="foreignkey")
        batch.drop_constraint("fk_projects_parish_id", type_="foreignkey")
        batch.drop_column("display_number")
        batch.drop_column("canton_id")
        batch.drop_column("parish_id")
        for column in ("country", "province", "canton"):
            batch.alter_column(column, nullable=False)
    op.drop_table("work_classifications")
    op.drop_table("parishes")
    op.drop_table("cantons")
    op.drop_table("provinces")
    op.drop_table("countries")
