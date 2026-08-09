from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import BigInteger, Numeric

from app.core.models import Base
from app.execution.schemas import DailyReportCreate
from app.schedules.schemas import ActivityCreate


def _fk_target(table_name: str, column_name: str) -> str:
    column = Base.metadata.tables[table_name].c[column_name]
    return next(iter(column.foreign_keys)).target_fullname


def test_execution_schema_has_normalized_foreign_keys_and_exact_numbers():
    assert _fk_target("daily_reports", "project_id") == "projects.id"
    assert _fk_target("daily_reports", "schedule_id") == "schedules.id"
    assert _fk_target("daily_activity_entries", "activity_id") == "schedule_activities.id"
    assert _fk_target("execution_cost_entries", "budget_item_id") == "budget_items.id"
    assert _fk_target("schedule_activities", "work_calendar_id") == "work_calendars.id"

    for table_name, column_name in (
        ("daily_reports", "working_hours"),
        ("daily_activity_entries", "quantity_today"),
        ("daily_activity_entries", "work_hours"),
        ("execution_cost_entries", "quantity"),
    ):
        column_type = Base.metadata.tables[table_name].c[column_name].type
        assert isinstance(column_type, Numeric)
        assert (column_type.precision, column_type.scale) == (18, 6)
    assert isinstance(
        Base.metadata.tables["execution_cost_entries"].c.unit_cost_cents.type,
        BigInteger,
    )


def test_daily_report_rejects_numeric_json_for_decimal_fields():
    with pytest.raises(ValidationError, match="texto decimal"):
        DailyReportCreate(
            project_id=uuid4(),
            schedule_id=uuid4(),
            report_date=date(2026, 8, 8),
            responsible="Residente",
            weather="despejado",
            working_hours=8,
            activities=[],
            costs=[],
        )


def test_daily_report_serializes_all_decimal_values_as_six_place_text():
    report = DailyReportCreate(
        project_id=uuid4(),
        schedule_id=uuid4(),
        report_date=date(2026, 8, 8),
        responsible="Residente",
        weather="nublado",
        working_hours="8",
        activities=[{
            "activity_id": uuid4(),
            "entry_status": "worked",
            "quantity_today": "2.5",
            "work_hours": "7.25",
            "crew_size": 4,
        }],
        costs=[{
            "activity_id": uuid4(),
            "budget_item_id": uuid4(),
            "category": "labor",
            "description": "Cuadrilla adicional",
            "quantity": "2",
            "unit_cost_cents": 1500,
        }],
    )

    dumped = report.model_dump(mode="json")
    assert dumped["working_hours"] == "8.000000"
    assert dumped["activities"][0]["quantity_today"] == "2.500000"
    assert dumped["costs"][0]["quantity"] == "2.000000"


def test_activity_accepts_an_optional_calendar_override():
    calendar_id = uuid4()
    activity = ActivityCreate(
        name="Hormigón simple",
        duration_days=2,
        work_calendar_id=calendar_id,
    )
    assert activity.work_calendar_id == calendar_id
