from uuid import UUID

from sqlalchemy import Date, Float, Numeric
from sqlalchemy.dialects import postgresql

from app.core.models import Base
from app.schedules import repository


SCHEDULE_TABLES = {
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
}


def test_schedule_schema_is_normalized_and_uses_exact_types():
    tables = Base.metadata.tables

    assert SCHEDULE_TABLES <= set(tables)
    for table_name in SCHEDULE_TABLES:
        for column in tables[table_name].c:
            assert not isinstance(column.type, Float)

    dependencies = tables["schedule_dependencies"].c
    assert {"predecessor_id", "successor_id", "dependency_type", "lag_days"} <= set(
        dependencies.keys()
    )
    assert "dependencies" not in tables["schedule_activities"].c
    assert "project_id" not in tables["schedules"].c
    assert str(tables["work_calendars"].c.hours_per_day.type) == "NUMERIC(18, 6)"
    assert isinstance(tables["schedule_activities"].c.planned_quantity.type, Numeric)
    assert isinstance(tables["schedule_progress_entries"].c.entry_date.type, Date)


def test_schedule_foreign_keys_cascade_the_owned_graph():
    tables = Base.metadata.tables

    assert next(iter(tables["schedules"].c.budget_id.foreign_keys)).ondelete == "CASCADE"
    assert next(iter(tables["schedules"].c.work_calendar_id.foreign_keys)).ondelete == "CASCADE"
    assert next(iter(tables["schedule_activities"].c.schedule_id.foreign_keys)).ondelete == "CASCADE"
    assert next(
        iter(tables["schedule_activity_budget_items"].c.budget_item_id.foreign_keys)
    ).ondelete == "CASCADE"
    assert next(iter(tables["schedule_baselines"].c.schedule_id.foreign_keys)).ondelete == "CASCADE"
    assert next(iter(tables["schedule_progress_entries"].c.activity_id.foreign_keys)).ondelete == "CASCADE"
    assert next(iter(tables["weekly_commitments"].c.activity_id.foreign_keys)).ondelete == "CASCADE"


def test_budget_item_bridge_has_reverse_lookup_index():
    table = Base.metadata.tables["schedule_activity_budget_items"]

    assert "ix_schedule_activity_budget_items_budget_item_id" in {
        index.name for index in table.indexes
    }


def test_baseline_snapshot_keeps_activity_identity_without_live_fk():
    activity_id = Base.metadata.tables["schedule_baseline_activities"].c.activity_id

    assert not activity_id.foreign_keys


def test_project_schedule_lock_query_uses_postgresql_for_update():
    captured = {}

    class _Rows:
        def all(self):
            return []

    class _Session:
        def scalars(self, statement):
            captured["statement"] = statement
            return _Rows()

    repository.list_schedules(
        _Session(),
        project_id=UUID("00000000-0000-0000-0000-000000000001"),
        include_archived=True,
        for_update=True,
    )
    sql = str(
        captured["statement"].compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "FOR UPDATE OF schedules" in sql


def test_weekly_plan_query_uses_postgresql_for_update():
    captured = {}

    class _Session:
        def scalar(self, statement):
            captured["statement"] = statement
            return None

    repository.get_weekly_plan(
        _Session(),
        UUID("00000000-0000-0000-0000-000000000001"),
        UUID("00000000-0000-0000-0000-000000000002"),
        for_update=True,
    )
    sql = str(captured["statement"].compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE" in sql


def test_calendar_query_uses_postgresql_for_update():
    captured = {}

    class _Session:
        def scalar(self, statement):
            captured["statement"] = statement
            return None

    repository.get_calendar(
        _Session(),
        UUID("00000000-0000-0000-0000-000000000001"),
        for_update=True,
    )
    sql = str(captured["statement"].compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE" in sql
