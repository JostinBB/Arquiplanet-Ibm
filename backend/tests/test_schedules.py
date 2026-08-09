from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import event, select

from app.apus.models import Apu, ApuVersion
from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.locations.models import Canton
from app.projects.models import Project, Unit
from app.schedules.models import Schedule, WorkCalendar


@pytest.fixture
def published_budget(session):
    canton = session.scalar(select(Canton).where(Canton.name == "Cuenca"))
    unit = Unit(
        code="m3-schedule",
        name="Metro cúbico cronograma",
        symbol="m³",
        dimension="volume",
    )
    project = Project(
        display_number=1,
        code="PRJ-SCHEDULE-001",
        name="Casa Paccha",
        canton_id=canton.id,
        base_date=date(2026, 8, 1),
    )
    session.add_all((unit, project))
    session.flush()
    apu = Apu(
        display_number=1,
        code="APU-SCHEDULE-001",
        name="Excavación manual",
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
        direct_cost_cents=1200,
        unit_price_cents=1200,
        published_at=datetime(2026, 8, 1, tzinfo=UTC),
    )
    budget = Budget(
        display_number=1,
        project_id=project.id,
        code="PRES-SCHEDULE-001",
        name="Presupuesto casa",
        base_date=date(2026, 8, 1),
        status="published",
        published_at=datetime(2026, 8, 1, tzinfo=UTC),
        row_version=2,
    )
    session.add_all((version, budget))
    session.flush()
    section = BudgetSection(
        budget_id=budget.id,
        code="01",
        name="OBRAS PRELIMINARES",
        classification="preliminares",
        sort_order=1,
    )
    session.add(section)
    session.flush()
    items = [
        BudgetItem(
            section_id=section.id,
            code="01.001",
            description="Excavación manual",
            quantity=Decimal("10.000000"),
            unit_id=unit.id,
            apu_version_id=version.id,
            unit_price_cents=1200,
            subtotal_cents=12000,
            sort_order=1,
        ),
        BudgetItem(
            section_id=section.id,
            code="01.002",
            description="Relleno compactado",
            quantity=Decimal("6.000000"),
            unit_id=unit.id,
            apu_version_id=version.id,
            unit_price_cents=900,
            subtotal_cents=5400,
            sort_order=2,
        ),
    ]
    session.add_all(items)
    session.commit()
    return {
        "project_id": str(project.id),
        "budget_id": str(budget.id),
        "item_ids": [str(item.id) for item in items],
    }


def _generate(client, graph, *, item_ids=None):
    response = client.post(
        "/api/v1/schedules/from-budget",
        json={
            "budget_id": graph["budget_id"],
            "budget_item_ids": item_ids or graph["item_ids"],
            "name": "Cronograma Casa Paccha",
            "start_date": "2026-08-10",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _another_published_budget(session, graph):
    source_item = session.get(BudgetItem, UUID(graph["item_ids"][0]))
    budget = Budget(
        display_number=2,
        project_id=UUID(graph["project_id"]),
        code="PRES-SCHEDULE-002",
        name="Segundo presupuesto publicado",
        base_date=date(2026, 8, 2),
        status="published",
        published_at=datetime(2026, 8, 2, tzinfo=UTC),
        row_version=2,
    )
    session.add(budget)
    session.flush()
    section = BudgetSection(
        budget_id=budget.id,
        code="01",
        name="OBRAS PRELIMINARES",
        classification="preliminares",
        sort_order=1,
    )
    session.add(section)
    session.flush()
    item = BudgetItem(
        section_id=section.id,
        code="01.001",
        description="Actividad del segundo cronograma",
        quantity=Decimal("2.000000"),
        unit_id=source_item.unit_id,
        apu_version_id=source_item.apu_version_id,
        unit_price_cents=source_item.unit_price_cents,
        subtotal_cents=source_item.unit_price_cents * 2,
        sort_order=1,
    )
    session.add(item)
    session.commit()
    return {
        "project_id": graph["project_id"],
        "budget_id": str(budget.id),
        "item_ids": [str(item.id)],
    }


def test_creates_cuenca_default_calendar_with_fixed_decimal_contract(
    client, published_budget
):
    response = client.post(
        "/api/v1/work-calendars",
        json={
            "project_id": published_budget["project_id"],
            "name": "Jornada Cuenca",
        },
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["hours_per_day"] == "8.000000"
    assert payload["timezone"] == "America/Guayaquil"
    assert payload["is_default"] is True
    assert [day["weekday"] for day in payload["weekdays"] if day["is_working"]] == [
        0,
        1,
        2,
        3,
        4,
    ]


def test_archived_project_cannot_create_schedule_using_existing_calendar(
    client, published_budget
):
    calendar = client.post(
        "/api/v1/work-calendars",
        json={
            "project_id": published_budget["project_id"],
            "name": "Jornada Cuenca",
        },
    )
    assert calendar.status_code == 201, calendar.text
    archived = client.post(
        f"/api/v1/projects/{published_budget['project_id']}/archive"
    )
    assert archived.status_code == 200, archived.text

    response = client.post(
        "/api/v1/schedules",
        json={
            "budget_id": published_budget["budget_id"],
            "name": "Cronograma no permitido",
            "start_date": "2026-08-10",
            "work_calendar_id": calendar.json()["id"],
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"
    calendar_update = client.patch(
        f"/api/v1/work-calendars/{calendar.json()['id']}",
        json={
            "row_version": calendar.json()["row_version"],
            "name": "Calendario archivado no editable",
        },
    )
    assert calendar_update.status_code == 404
    assert calendar_update.json()["error"]["code"] == "CALENDAR_NOT_FOUND"


def test_calendar_rejects_null_required_update_and_preserves_default_on_conflict(
    client, published_budget
):
    created = client.post(
        "/api/v1/work-calendars",
        json={
            "project_id": published_budget["project_id"],
            "name": "Jornada principal",
        },
    ).json()
    null_name = client.patch(
        f"/api/v1/work-calendars/{created['id']}",
        json={"row_version": created["row_version"], "name": None},
    )
    assert null_name.status_code == 422

    conflict = client.patch(
        f"/api/v1/work-calendars/{created['id']}",
        json={
            "row_version": created["row_version"],
            "name": "Nombre que no debe persistir",
            "is_default": False,
        },
    )
    assert conflict.status_code == 409
    stored = client.get(f"/api/v1/work-calendars/{created['id']}").json()
    assert stored["name"] == "Jornada principal"
    assert stored["is_default"] is True


def test_working_weekday_change_invalidates_dates_until_recalculation(
    client, published_budget
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    activity = schedule["activities"][0]
    updated = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 2},
    )
    assert updated.status_code == 200, updated.text
    calculated = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["activities"][0]["planned_finish"] == "2026-08-11"
    calendar = client.get(
        f"/api/v1/work-calendars/{schedule['work_calendar_id']}"
    ).json()

    changed = client.patch(
        f"/api/v1/work-calendars/{calendar['id']}",
        json={
            "row_version": calendar["row_version"],
            "working_weekdays": [0, 2, 3, 4, 5],
        },
    )

    assert changed.status_code == 200, changed.text
    stale = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert stale["row_version"] == calculated.json()["row_version"] + 1
    assert stale["activities"][0]["planned_start"] is None
    assert stale["activities"][0]["early_finish"] is None
    recalculated = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")
    assert recalculated.status_code == 200, recalculated.text
    assert recalculated.json()["activities"][0]["planned_finish"] == "2026-08-12"


def test_calendar_exception_invalidates_dates_until_recalculation(
    client, published_budget
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    activity = schedule["activities"][0]
    updated = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 2},
    )
    assert updated.status_code == 200, updated.text
    calculated = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")
    assert calculated.status_code == 200, calculated.text

    exception = client.post(
        f"/api/v1/work-calendars/{schedule['work_calendar_id']}/exceptions",
        json={
            "exception_date": "2026-08-11",
            "is_working": False,
            "description": "Feriado local",
        },
    )

    assert exception.status_code == 201, exception.text
    stale = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert stale["row_version"] == calculated.json()["row_version"] + 1
    assert stale["activities"][0]["planned_finish"] is None
    recalculated = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")
    assert recalculated.status_code == 200, recalculated.text
    assert recalculated.json()["activities"][0]["planned_finish"] == "2026-08-12"


def test_calendar_name_conflict_rolls_back_pending_date_invalidation(
    client, published_budget
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    activity = schedule["activities"][0]
    updated = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 2},
    )
    assert updated.status_code == 200, updated.text
    calculated = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")
    assert calculated.status_code == 200, calculated.text
    existing_name = client.post(
        "/api/v1/work-calendars",
        json={
            "project_id": published_budget["project_id"],
            "name": "Jornada alterna",
        },
    )
    assert existing_name.status_code == 201, existing_name.text
    calendar = client.get(
        f"/api/v1/work-calendars/{schedule['work_calendar_id']}"
    ).json()

    conflict = client.patch(
        f"/api/v1/work-calendars/{calendar['id']}",
        json={
            "row_version": calendar["row_version"],
            "name": "Jornada alterna",
            "working_weekdays": [0, 2, 3, 4, 5],
        },
    )

    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CALENDAR_NAME_EXISTS"
    stored = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert stored["row_version"] == calculated.json()["row_version"]
    assert stored["activities"][0]["planned_finish"] == "2026-08-11"


def test_generates_only_selected_published_budget_items(client, published_budget):
    chosen = [published_budget["item_ids"][1]]

    payload = _generate(client, published_budget, item_ids=chosen)

    assert [link["budget_item_id"] for link in payload["activity_budget_items"]] == chosen
    assert [activity["name"] for activity in payload["activities"]] == [
        "Relleno compactado"
    ]
    assert payload["activities"][0]["duration_days"] is None
    assert payload["activities"][0]["duration_source"] == "missing"
    assert "wbs_code" not in payload["activities"][0]


def test_schedule_list_and_detail_are_usable_without_internal_codes(
    client, published_budget
):
    created = client.post(
        "/api/v1/schedules",
        json={
            "budget_id": published_budget["budget_id"],
            "name": "Cronograma manual",
            "start_date": "2026-08-10",
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["activities"] == []
    assert payload["project_id"] == published_budget["project_id"]

    listed = client.get(
        "/api/v1/schedules",
        params={"project_id": published_budget["project_id"]},
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [payload["id"]]
    detail = client.get(f"/api/v1/schedules/{payload['id']}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Cronograma manual"


def test_schedule_list_query_count_is_constant_for_multiple_snapshots(
    client, published_budget, session
):
    first = _generate(client, published_budget)
    second_graph = _another_published_budget(session, published_budget)
    second = _generate(client, second_graph)
    engine = session.get_bind()

    def counted_get(params):
        statements = []

        def count_statement(_conn, _cursor, statement, _parameters, _context, _many):
            statements.append(statement)

        session.expire_all()
        event.listen(engine, "before_cursor_execute", count_statement)
        try:
            response = client.get("/api/v1/schedules", params=params)
        finally:
            event.remove(engine, "before_cursor_execute", count_statement)
        return response, len(statements)

    one, one_count = counted_get({"budget_id": published_budget["budget_id"]})
    many, many_count = counted_get({"project_id": published_budget["project_id"]})

    assert one.status_code == 200, one.text
    assert [item["id"] for item in one.json()] == [first["id"]]
    assert many.status_code == 200, many.text
    assert {item["id"] for item in many.json()} == {first["id"], second["id"]}
    assert many_count == one_count
    assert many_count <= 12


def test_schedule_list_pagination_is_bounded_and_preserves_array_contract(
    client, published_budget, session
):
    first = _generate(client, published_budget)
    second_graph = _another_published_budget(session, published_budget)
    second = _generate(client, second_graph)

    first_page = client.get(
        "/api/v1/schedules",
        params={"project_id": published_budget["project_id"], "limit": 1, "offset": 0},
    )
    second_page = client.get(
        "/api/v1/schedules",
        params={"project_id": published_budget["project_id"], "limit": 1, "offset": 1},
    )

    assert first_page.status_code == 200, first_page.text
    assert second_page.status_code == 200, second_page.text
    assert len(first_page.json()) == len(second_page.json()) == 1
    assert {first_page.json()[0]["id"], second_page.json()[0]["id"]} == {
        first["id"],
        second["id"],
    }
    assert client.get("/api/v1/schedules", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/schedules", params={"limit": 101}).status_code == 422
    assert client.get("/api/v1/schedules", params={"offset": -1}).status_code == 422


def test_archived_schedule_is_hidden_by_default_but_remains_consultable(
    client, published_budget
):
    schedule = _generate(client, published_budget)
    archived = client.post(
        f"/api/v1/projects/{published_budget['project_id']}/archive"
    )
    assert archived.status_code == 200, archived.text

    assert client.get(f"/api/v1/schedules/{schedule['id']}").status_code == 404
    detail = client.get(
        f"/api/v1/schedules/{schedule['id']}",
        params={"include_archived": True},
    )
    listed = client.get(
        "/api/v1/schedules",
        params={
            "project_id": published_budget["project_id"],
            "include_archived": True,
        },
    )

    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "archived"
    assert [item["id"] for item in listed.json()] == [schedule["id"]]


def test_generation_rejects_draft_budget(client, published_budget, session):
    budget = session.get(Budget, UUID(published_budget["budget_id"]))
    budget.status = "draft"
    session.commit()

    response = client.post(
        "/api/v1/schedules/from-budget",
        json={
            "budget_id": published_budget["budget_id"],
            "budget_item_ids": [published_budget["item_ids"][0]],
            "name": "No permitido",
            "start_date": "2026-08-10",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BUDGET_NOT_PUBLISHED"


def test_generation_rejects_duplicate_selected_items(client, published_budget):
    item_id = published_budget["item_ids"][0]

    response = client.post(
        "/api/v1/schedules/from-budget",
        json={
            "budget_id": published_budget["budget_id"],
            "budget_item_ids": [item_id, item_id],
            "name": "Duplicado",
            "start_date": "2026-08-10",
        },
    )

    assert response.status_code == 422


def test_productivity_update_calculates_exact_ceiling_duration(client, published_budget):
    schedule = _generate(client, published_budget, item_ids=[published_budget["item_ids"][0]])
    activity = schedule["activities"][0]

    response = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={
            "row_version": activity["row_version"],
            "daily_productivity": "3.000000",
            "crews": 1,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["duration_days"] == 4
    assert response.json()["duration_source"] == "productivity"


def test_activity_update_rejects_manual_duration_and_productivity_together(
    client, published_budget
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    activity = schedule["activities"][0]

    response = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={
            "row_version": activity["row_version"],
            "duration_days": 4,
            "daily_productivity": "3.000000",
        },
    )

    assert response.status_code == 422
    stored = client.get(f"/api/v1/schedules/{schedule['id']}").json()["activities"][0]
    assert stored["duration_days"] is None
    assert stored["daily_productivity"] is None


def test_invalid_activity_update_does_not_leak_partial_state(client, published_budget):
    schedule = _generate(client, published_budget, item_ids=[published_budget["item_ids"][0]])
    activity = schedule["activities"][0]
    with_productivity = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={
            "row_version": activity["row_version"],
            "daily_productivity": "2.000000",
        },
    ).json()

    rejected = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={
            "row_version": with_productivity["row_version"],
            "planned_quantity": None,
        },
    )

    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "ACTIVITY_QUANTITY_REQUIRED"
    stored = client.get(f"/api/v1/schedules/{schedule['id']}").json()["activities"][0]
    assert stored["planned_quantity"] == "10.000000"
    assert stored["duration_days"] == 5


def test_zero_duration_is_reserved_for_milestones(client, published_budget):
    schedule = _generate(client, published_budget, item_ids=[published_budget["item_ids"][0]])
    activity = schedule["activities"][0]

    invalid_create = client.post(
        f"/api/v1/schedules/{schedule['id']}/activities",
        json={"name": "Actividad imposible", "duration_days": 0},
    )
    assert invalid_create.status_code == 422

    invalid_update = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 0},
    )
    assert invalid_update.status_code == 422
    assert invalid_update.json()["error"]["code"] == "ACTIVITY_DURATION_INVALID"

    milestone = client.post(
        f"/api/v1/schedules/{schedule['id']}/activities",
        json={"name": "Inicio de obra", "activity_type": "milestone", "duration_days": 0},
    )
    assert milestone.status_code == 201, milestone.text
    assert milestone.json()["duration_days"] == 0
    assert milestone.json()["duration_source"] == "milestone"

    positive_milestone = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{milestone.json()['id']}",
        json={"row_version": milestone.json()["row_version"], "duration_days": 2},
    )
    assert positive_milestone.status_code == 422
    assert positive_milestone.json()["error"]["code"] == (
        "MILESTONE_DURATION_INVALID"
    )


def test_add_activity_preserves_explicit_zero_sort_order(client, published_budget):
    schedule = _generate(client, published_budget)

    response = client.post(
        f"/api/v1/schedules/{schedule['id']}/activities",
        json={"name": "Primera actividad", "duration_days": 1, "sort_order": 0},
    )

    assert response.status_code == 201, response.text
    assert response.json()["sort_order"] == 0
    detail = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert detail["activities"][0]["id"] == response.json()["id"]


def test_activity_parent_hierarchy_rejects_indirect_cycle(client, published_budget):
    schedule = _generate(client, published_budget)
    first, second = schedule["activities"]
    first_update = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{first['id']}",
        json={"row_version": first["row_version"], "parent_id": second["id"]},
    )
    assert first_update.status_code == 200, first_update.text

    response = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{second['id']}",
        json={"row_version": second["row_version"], "parent_id": first["id"]},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ACTIVITY_PARENT_CYCLE"
    detail = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    stored_second = next(item for item in detail["activities"] if item["id"] == second["id"])
    assert stored_second["parent_id"] is None


def test_dependency_cycle_is_rejected_before_persistence(client, published_budget):
    schedule = _generate(client, published_budget)
    first, second = schedule["activities"]
    created = client.post(
        f"/api/v1/schedules/{schedule['id']}/dependencies",
        json={
            "predecessor_id": first["id"],
            "successor_id": second["id"],
            "dependency_type": "FS",
            "lag_days": 0,
        },
    )
    assert created.status_code == 201, created.text

    response = client.post(
        f"/api/v1/schedules/{schedule['id']}/dependencies",
        json={
            "predecessor_id": second["id"],
            "successor_id": first["id"],
            "dependency_type": "FS",
            "lag_days": 0,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SCHEDULE_DEPENDENCY_CYCLE"
    detail = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert len(detail["dependencies"]) == 1


def test_recalculate_uses_working_calendar_and_exception(client, published_budget):
    schedule = _generate(client, published_budget)
    calendar_id = schedule["work_calendar_id"]
    exception = client.post(
        f"/api/v1/work-calendars/{calendar_id}/exceptions",
        json={
            "exception_date": "2026-08-12",
            "is_working": False,
            "description": "Feriado local",
        },
    )
    assert exception.status_code == 201, exception.text
    for activity in schedule["activities"]:
        response = client.patch(
            f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
            json={"row_version": activity["row_version"], "duration_days": 2},
        )
        assert response.status_code == 200, response.text
    first, second = schedule["activities"]
    dependency = client.post(
        f"/api/v1/schedules/{schedule['id']}/dependencies",
        json={
            "predecessor_id": first["id"],
            "successor_id": second["id"],
            "dependency_type": "FS",
            "lag_days": 0,
        },
    )
    assert dependency.status_code == 201, dependency.text

    response = client.post(f"/api/v1/schedules/{schedule['id']}/recalculate")

    assert response.status_code == 200, response.text
    activities = response.json()["activities"]
    assert activities[0]["early_start"] == "2026-08-10"
    assert activities[0]["early_finish"] == "2026-08-11"
    assert activities[1]["early_start"] == "2026-08-13"


def test_duplicate_calendar_exception_returns_stable_conflict(client, published_budget):
    schedule = _generate(client, published_budget)
    payload = {
        "exception_date": "2026-08-12",
        "is_working": False,
        "description": "Feriado local",
    }
    first = client.post(
        f"/api/v1/work-calendars/{schedule['work_calendar_id']}/exceptions",
        json=payload,
    )
    assert first.status_code == 201, first.text

    duplicate = client.post(
        f"/api/v1/work-calendars/{schedule['work_calendar_id']}/exceptions",
        json=payload,
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CALENDAR_EXCEPTION_EXISTS"


def test_duplicate_dependency_returns_stable_conflict(client, published_budget):
    schedule = _generate(client, published_budget)
    first, second = schedule["activities"]
    payload = {
        "predecessor_id": first["id"],
        "successor_id": second["id"],
        "dependency_type": "FS",
        "lag_days": 0,
    }
    assert client.post(
        f"/api/v1/schedules/{schedule['id']}/dependencies", json=payload
    ).status_code == 201

    duplicate = client.post(
        f"/api/v1/schedules/{schedule['id']}/dependencies", json=payload
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "SCHEDULE_DEPENDENCY_EXISTS"


def test_baseline_snapshot_is_immutable_after_activity_change(client, published_budget):
    schedule = _generate(client, published_budget, item_ids=[published_budget["item_ids"][0]])
    activity = schedule["activities"][0]
    updated = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 3},
    ).json()
    assert client.post(f"/api/v1/schedules/{schedule['id']}/recalculate").status_code == 200
    baseline_response = client.post(
        f"/api/v1/schedules/{schedule['id']}/baselines",
        json={"name": "Contrato", "reason": "Aprobado por el cliente"},
    )
    assert baseline_response.status_code == 201, baseline_response.text
    baseline = baseline_response.json()

    changed = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": updated["row_version"], "duration_days": 9},
    )
    assert changed.status_code == 200, changed.text
    stored = client.get(
        f"/api/v1/schedules/{schedule['id']}/baselines/{baseline['id']}"
    ).json()

    assert stored["activities"][0]["duration_days"] == 3


def test_progress_correction_is_append_only_and_must_supersede_current_entry(
    client, published_budget
):
    schedule = _generate(client, published_budget, item_ids=[published_budget["item_ids"][0]])
    activity_id = schedule["activities"][0]["id"]
    first_response = client.post(
        f"/api/v1/schedules/{schedule['id']}/progress",
        json={
            "activity_id": activity_id,
            "entry_date": "2026-08-14",
            "cumulative_quantity": "5.000000",
            "cumulative_percent": "50.00",
            "observation": "Medición semanal",
        },
    )
    assert first_response.status_code == 201, first_response.text
    first = first_response.json()

    rejected = client.post(
        f"/api/v1/schedules/{schedule['id']}/progress",
        json={
            "activity_id": activity_id,
            "entry_date": "2026-08-15",
            "cumulative_quantity": "4.000000",
            "cumulative_percent": "40.00",
        },
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "PROGRESS_DECREASE_REQUIRES_CORRECTION"

    correction = client.post(
        f"/api/v1/schedules/{schedule['id']}/progress",
        json={
            "activity_id": activity_id,
            "entry_date": "2026-08-15",
            "cumulative_quantity": "4.000000",
            "cumulative_percent": "40.00",
            "supersedes_entry_id": first["id"],
            "observation": "Corrección de medición",
        },
    )
    assert correction.status_code == 201, correction.text

    detail = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    assert len(detail["progress_entries"]) == 2
    assert detail["progress_entries"][0]["cumulative_quantity"] == "5.000000"
    assert detail["progress_entries"][1]["supersedes_entry_id"] == first["id"]


def test_progress_current_value_follows_append_correction_history(
    client, published_budget
):
    schedule = _generate(
        client, published_budget, item_ids=[published_budget["item_ids"][0]]
    )
    activity_id = schedule["activities"][0]["id"]

    def record(entry_date, quantity, percent, supersedes=None):
        payload = {
            "activity_id": activity_id,
            "entry_date": entry_date,
            "cumulative_quantity": quantity,
            "cumulative_percent": percent,
        }
        if supersedes:
            payload["supersedes_entry_id"] = supersedes
        return client.post(
            f"/api/v1/schedules/{schedule['id']}/progress", json=payload
        )

    assert record("2026-08-14", "5.000000", "50.00").status_code == 201
    second = record("2026-08-15", "6.000000", "60.00")
    assert second.status_code == 201
    correction = record(
        "2026-08-15",
        "5.500000",
        "55.00",
        supersedes=second.json()["id"],
    )
    assert correction.status_code == 201, correction.text

    decreasing_from_correction = record("2026-08-16", "5.250000", "52.50")

    assert decreasing_from_correction.status_code == 409
    assert decreasing_from_correction.json()["error"]["code"] == (
        "PROGRESS_DECREASE_REQUIRES_CORRECTION"
    )


def test_progress_correction_cannot_break_previous_valid_history(
    client, published_budget
):
    schedule = _generate(
        client, published_budget, item_ids=[published_budget["item_ids"][0]]
    )
    activity_id = schedule["activities"][0]["id"]

    def record(entry_date, quantity, percent, supersedes=None):
        payload = {
            "activity_id": activity_id,
            "entry_date": entry_date,
            "cumulative_quantity": quantity,
            "cumulative_percent": percent,
        }
        if supersedes:
            payload["supersedes_entry_id"] = supersedes
        return client.post(
            f"/api/v1/schedules/{schedule['id']}/progress", json=payload
        )

    assert record("2026-08-14", "5.000000", "50.00").status_code == 201
    current = record("2026-08-15", "6.000000", "60.00")
    assert current.status_code == 201

    below_previous = record(
        "2026-08-15",
        "4.000000",
        "40.00",
        supersedes=current.json()["id"],
    )
    before_previous_date = record(
        "2026-08-13",
        "5.500000",
        "55.00",
        supersedes=current.json()["id"],
    )

    assert below_previous.status_code == 409
    assert below_previous.json()["error"]["code"] == "PROGRESS_CORRECTION_BEFORE_HISTORY"
    assert before_previous_date.status_code == 409
    assert before_previous_date.json()["error"]["code"] == (
        "PROGRESS_CORRECTION_DATE_BEFORE_HISTORY"
    )


def test_project_delete_cascades_schedule_that_has_only_draft_data(
    client, published_budget, session
):
    schedule = _generate(client, published_budget)

    response = client.delete(f"/api/v1/projects/{published_budget['project_id']}")

    assert response.status_code == 204, response.text
    assert session.get(Schedule, UUID(schedule["id"])) is None
    assert session.scalar(select(WorkCalendar).where(
        WorkCalendar.project_id == UUID(published_budget["project_id"])
    )) is None


def test_project_delete_rejects_schedule_with_official_baseline(
    client, published_budget, session
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    activity = schedule["activities"][0]
    updated = client.patch(
        f"/api/v1/schedules/{schedule['id']}/activities/{activity['id']}",
        json={"row_version": activity["row_version"], "duration_days": 2},
    )
    assert updated.status_code == 200, updated.text
    assert client.post(f"/api/v1/schedules/{schedule['id']}/recalculate").status_code == 200
    baseline = client.post(
        f"/api/v1/schedules/{schedule['id']}/baselines",
        json={"name": "Contrato", "reason": "Aprobación contractual"},
    )
    assert baseline.status_code == 201, baseline.text

    response = client.delete(f"/api/v1/projects/{published_budget['project_id']}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_HAS_OFFICIAL_SCHEDULE"
    assert session.get(Project, UUID(published_budget["project_id"])) is not None
    assert session.get(Schedule, UUID(schedule["id"])) is not None


def test_project_delete_rejects_schedule_with_progress_history(
    client, published_budget, session
):
    schedule = _generate(
        client,
        published_budget,
        item_ids=[published_budget["item_ids"][0]],
    )
    progress = client.post(
        f"/api/v1/schedules/{schedule['id']}/progress",
        json={
            "activity_id": schedule["activities"][0]["id"],
            "entry_date": "2026-08-14",
            "cumulative_quantity": "1.000000",
            "cumulative_percent": "10.00",
        },
    )
    assert progress.status_code == 201, progress.text

    response = client.delete(f"/api/v1/projects/{published_budget['project_id']}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_HAS_OFFICIAL_SCHEDULE"
    assert session.get(Project, UUID(published_budget["project_id"])) is not None


def test_project_delete_rejects_locked_weekly_plan(client, published_budget, session):
    schedule = _generate(client, published_budget)
    plan = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans",
        json={"week_start": "2026-08-10"},
    ).json()
    commitment = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/commitments",
        json={"activity_id": schedule["activities"][0]["id"]},
    )
    assert commitment.status_code == 201, commitment.text
    locked = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/lock"
    )
    assert locked.status_code == 200, locked.text

    response = client.delete(f"/api/v1/projects/{published_budget['project_id']}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_HAS_OFFICIAL_SCHEDULE"
    assert session.get(Project, UUID(published_budget["project_id"])) is not None
