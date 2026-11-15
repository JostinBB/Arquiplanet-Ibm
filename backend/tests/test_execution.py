from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select

from app.apus.models import Apu, ApuVersion
from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.locations.models import Canton
from app.execution.models import DailyReport
from app.projects.models import Project, Unit
from app.schedules.models import (
    Schedule,
    ScheduleActivity,
    ScheduleActivityBudgetItem,
    WorkCalendar,
    WorkCalendarWeekday,
)


@dataclass(frozen=True)
class PlannedProjectSeed:
    project_id: str
    schedule_id: str
    activity_id: str
    budget_item_id: str


@pytest.fixture
def planned_project(session) -> PlannedProjectSeed:
    canton = session.scalar(select(Canton).where(Canton.name == "Cuenca"))
    unit = Unit(
        code="m3-execution",
        name="Metro cúbico ejecución",
        symbol="m³",
        dimension="volume",
    )
    project = Project(
        display_number=81,
        code="PRJ-EXECUTION",
        name="Casa ejecución",
        canton_id=canton.id,
        base_date=date(2026, 8, 1),
    )
    session.add_all((unit, project))
    session.flush()
    apu = Apu(
        display_number=81,
        code="APU-EXECUTION",
        name="Hormigón simple",
        output_unit_id=unit.id,
        scope="general",
        status="published",
    )
    session.add(apu)
    session.flush()
    version = ApuVersion(
        apu_id=apu.id,
        version_number=1,
        status="published",
        base_date=date(2026, 8, 1),
        direct_cost_cents=10_000,
        unit_price_cents=10_000,
        published_at=datetime(2026, 8, 1, tzinfo=UTC),
    )
    budget = Budget(
        display_number=81,
        project_id=project.id,
        code="PRES-EXECUTION",
        name="Presupuesto ejecución",
        base_date=date(2026, 8, 1),
        status="published",
        published_at=datetime(2026, 8, 1, tzinfo=UTC),
        direct_total_cents=100_000,
        total_cents=100_000,
        row_version=2,
    )
    calendar = WorkCalendar(
        project_id=project.id,
        name="Jornada ejecución",
        hours_per_day=Decimal("8.000000"),
        timezone="America/Guayaquil",
        is_default=True,
    )
    session.add_all((version, budget, calendar))
    session.flush()
    session.add_all(
        WorkCalendarWeekday(
            calendar_id=calendar.id,
            weekday=weekday,
            is_working=weekday < 5,
        )
        for weekday in range(7)
    )
    section = BudgetSection(
        budget_id=budget.id,
        code="01",
        name="CIMENTACIÓN",
        classification="cimentacion",
        sort_order=1,
    )
    session.add(section)
    session.flush()
    item = BudgetItem(
        section_id=section.id,
        code="01.001",
        description="Hormigón simple",
        quantity=Decimal("10.000000"),
        unit_id=unit.id,
        apu_version_id=version.id,
        unit_price_cents=10_000,
        subtotal_cents=100_000,
        sort_order=1,
    )
    session.add(item)
    session.flush()
    schedule = Schedule(
        budget_id=budget.id,
        work_calendar_id=calendar.id,
        name="Cronograma ejecución",
        start_date=date(2026, 8, 3),
        status="active",
    )
    session.add(schedule)
    session.flush()
    activity = ScheduleActivity(
        schedule_id=schedule.id,
        wbs_code="ACT-0001",
        name="Hormigón simple",
        activity_type="activity",
        planned_start=date(2026, 8, 3),
        planned_finish=date(2026, 8, 7),
        duration_days=5,
        planned_quantity=Decimal("10.000000"),
        daily_productivity=Decimal("2.000000"),
        crews=1,
        duration_source="productivity",
        status="planned",
        sort_order=1,
    )
    session.add(activity)
    session.flush()
    session.add(
        ScheduleActivityBudgetItem(
            activity_id=activity.id,
            budget_item_id=item.id,
            allocated_quantity=Decimal("10.000000"),
        )
    )
    session.commit()
    return PlannedProjectSeed(
        project_id=str(project.id),
        schedule_id=str(schedule.id),
        activity_id=str(activity.id),
        budget_item_id=str(item.id),
    )


def daily_payload(seed: PlannedProjectSeed) -> dict[str, object]:
    return {
        "project_id": seed.project_id,
        "schedule_id": seed.schedule_id,
        "report_date": "2026-08-05",
        "responsible": "Arq. Jostin",
        "weather": "despejado",
        "working_hours": "8.000000",
        "general_notes": "Jornada normal",
        "activities": [{
            "activity_id": seed.activity_id,
            "entry_status": "worked",
            "quantity_today": "2.000000",
            "work_hours": "8.000000",
            "crew_size": 4,
            "remaining_duration_days": 4,
        }],
        "costs": [{
            "activity_id": seed.activity_id,
            "budget_item_id": seed.budget_item_id,
            "category": "labor",
            "description": "Cuadrilla adicional",
            "quantity": "2.000000",
            "unit_cost_cents": 1_250,
        }],
    }


def test_daily_report_is_atomic_and_published_is_immutable(client, planned_project):
    response = client.post("/api/v1/daily-reports", json=daily_payload(planned_project))
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["status"] == "draft"
    assert created["costs"][0]["total_cents"] == 2_500

    published_response = client.post(
        f"/api/v1/daily-reports/{created['id']}/publish"
    )
    assert published_response.status_code == 200, published_response.text
    published = published_response.json()
    assert published["status"] == "published"

    patch = client.patch(
        f"/api/v1/daily-reports/{created['id']}",
        json={"row_version": published["row_version"], "responsible": "Otro"},
    )
    assert patch.status_code == 409
    assert patch.json()["error"]["code"] == "DAILY_REPORT_IMMUTABLE"


def test_published_correction_replaces_effective_report_and_preserves_history(
    client, session, planned_project
):
    original = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()
    client.post(f"/api/v1/daily-reports/{original['id']}/publish")

    correction_response = client.post(
        f"/api/v1/daily-reports/{original['id']}/correct",
        json={"reason": "Cantidad digitada incorrectamente"},
    )
    assert correction_response.status_code == 201, correction_response.text
    correction = correction_response.json()
    assert correction["status"] == "draft"
    assert correction["corrects_report_id"] == original["id"]

    updated = client.patch(
        f"/api/v1/daily-reports/{correction['id']}",
        json={
            "row_version": correction["row_version"],
            "activities": [{
                "activity_id": planned_project.activity_id,
                "entry_status": "worked",
                "quantity_today": "3.000000",
                "work_hours": "8.000000",
                "crew_size": 4,
                "remaining_duration_days": 3,
            }],
        },
    ).json()
    published = client.post(
        f"/api/v1/daily-reports/{correction['id']}/publish"
    )
    assert published.status_code == 200, published.text

    assert client.get(f"/api/v1/daily-reports/{original['id']}").json()["status"] == "corrected"
    effective = client.get(
        "/api/v1/daily-reports",
        params={"schedule_id": planned_project.schedule_id, "status": "published"},
    ).json()
    assert [row["id"] for row in effective] == [correction["id"]]
    assert updated["activities"][0]["quantity_today"] == "3.000000"
    assert updated["costs"][0]["total_cents"] == 2_500

    session.delete(session.get(DailyReport, UUID(correction["id"])))
    session.flush()
    session.delete(session.get(DailyReport, UUID(original["id"])))
    session.commit()


def test_daily_report_rejects_activity_outside_schedule(client, planned_project):
    payload = daily_payload(planned_project)
    payload["activities"][0]["activity_id"] = "00000000-0000-0000-0000-000000000001"

    response = client.post("/api/v1/daily-reports", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EXECUTION_ACTIVITY_MISMATCH"


def test_daily_report_patch_rejects_explicit_null_collections(client, planned_project):
    report = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()

    for field in ("activities", "costs"):
        response = client.patch(
            f"/api/v1/daily-reports/{report['id']}",
            json={"row_version": report["row_version"], field: None},
        )
        assert response.status_code == 422


def test_project_with_published_execution_cannot_be_deleted(client, planned_project):
    report = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()
    client.post(f"/api/v1/daily-reports/{report['id']}/publish")

    response = client.delete(f"/api/v1/projects/{planned_project.project_id}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_HAS_OFFICIAL_EXECUTION"


def test_actual_state_is_derived_from_effective_published_reports(client, planned_project):
    first = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()
    client.post(f"/api/v1/daily-reports/{first['id']}/publish")

    payload = daily_payload(planned_project)
    payload["report_date"] = "2026-08-06"
    payload["activities"][0].update({
        "entry_status": "completed",
        "quantity_today": "8.000000",
        "remaining_duration_days": 0,
    })
    second = client.post("/api/v1/daily-reports", json=payload).json()
    client.post(f"/api/v1/daily-reports/{second['id']}/publish")

    response = client.get(
        f"/api/v1/schedules/{planned_project.schedule_id}/actual-state",
        params={"status_date": "2026-08-06"},
    )

    assert response.status_code == 200, response.text
    state = response.json()[0]
    assert state["actual_start"] == "2026-08-05"
    assert state["actual_finish"] == "2026-08-06"
    assert state["cumulative_quantity"] == "10.000000"
    assert state["remaining_duration_days"] == 0
    assert state["status"] == "completed"


def test_activity_calendar_override_must_belong_to_same_project(
    client, session, planned_project
):
    canton = session.scalar(select(Canton).where(Canton.name == "Cuenca"))
    other_project = Project(
        display_number=82,
        code="PRJ-OTHER-CALENDAR",
        name="Otra obra",
        canton_id=canton.id,
        base_date=date(2026, 8, 1),
    )
    session.add(other_project)
    session.flush()
    other_calendar = WorkCalendar(
        project_id=other_project.id,
        name="Calendario ajeno",
        hours_per_day=Decimal("8.000000"),
        timezone="America/Guayaquil",
        is_default=True,
    )
    session.add(other_calendar)
    session.commit()

    response = client.post(
        f"/api/v1/schedules/{planned_project.schedule_id}/activities",
        json={
            "name": "Actividad con calendario ajeno",
            "duration_days": 1,
            "work_calendar_id": str(other_calendar.id),
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CALENDAR_PROJECT_MISMATCH"
