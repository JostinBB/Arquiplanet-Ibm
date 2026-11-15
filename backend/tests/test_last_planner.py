from tests.test_schedules import _generate, published_budget


def _weekly_plan(client, schedule_id, *, week_start="2026-08-10"):
    response = client.post(
        f"/api/v1/schedules/{schedule_id}/weekly-plans",
        json={"week_start": week_start, "notes": "Plan semanal"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _commitment(client, schedule_id, plan_id, activity_id, quantity="1.000000"):
    response = client.post(
        f"/api/v1/schedules/{schedule_id}/weekly-plans/{plan_id}/commitments",
        json={"activity_id": activity_id, "committed_quantity": quantity},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_constraint_moves_only_from_open_to_released_with_date(
    client, published_budget
):
    schedule = _generate(
        client, published_budget, item_ids=[published_budget["item_ids"][0]]
    )
    activity_id = schedule["activities"][0]["id"]
    created = client.post(
        f"/api/v1/schedules/{schedule['id']}/constraints",
        json={
            "activity_id": activity_id,
            "constraint_type": "materiales",
            "description": "Confirmar entrega de acero",
            "responsible": "Residente de obra",
            "required_by": "2026-08-14",
        },
    )
    assert created.status_code == 201, created.text
    constraint = created.json()
    assert constraint["status"] == "open"

    missing_date = client.patch(
        f"/api/v1/schedules/{schedule['id']}/constraints/{constraint['id']}",
        json={"status": "released"},
    )
    assert missing_date.status_code == 422

    released = client.patch(
        f"/api/v1/schedules/{schedule['id']}/constraints/{constraint['id']}",
        json={"status": "released", "released_on": "2026-08-13"},
    )
    assert released.status_code == 200, released.text
    assert released.json()["released_on"] == "2026-08-13"

    changed_release = client.patch(
        f"/api/v1/schedules/{schedule['id']}/constraints/{constraint['id']}",
        json={"status": "released", "released_on": "2026-08-14"},
    )
    assert changed_release.status_code == 409
    assert changed_release.json()["error"]["code"] == "CONSTRAINT_RELEASE_IMMUTABLE"

    reopened = client.patch(
        f"/api/v1/schedules/{schedule['id']}/constraints/{constraint['id']}",
        json={"status": "open"},
    )
    assert reopened.status_code == 409
    assert reopened.json()["error"]["code"] == "CONSTRAINT_RELEASE_IMMUTABLE"


def test_weekly_plan_requires_monday_and_exposes_six_week_window(
    client, published_budget
):
    schedule = _generate(client, published_budget)

    rejected = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans",
        json={"week_start": "2026-08-11"},
    )
    assert rejected.status_code == 422

    plan = _weekly_plan(client, schedule["id"])
    assert plan["week_start"] == "2026-08-10"
    assert plan["window_end"] == "2026-09-20"
    assert plan["status"] == "draft"

    duplicate = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans",
        json={"week_start": "2026-08-10"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "WEEKLY_PLAN_EXISTS"


def test_locked_plan_cannot_add_or_delete_commitments(client, published_budget):
    schedule = _generate(client, published_budget)
    plan = _weekly_plan(client, schedule["id"])
    commitment = _commitment(
        client,
        schedule["id"],
        plan["id"],
        schedule["activities"][0]["id"],
    )
    duplicate = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/commitments",
        json={"activity_id": schedule["activities"][0]["id"]},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "WEEKLY_COMMITMENT_EXISTS"
    locked = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/lock"
    )
    assert locked.status_code == 200, locked.text
    assert locked.json()["status"] == "locked"

    add_response = client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/commitments",
        json={"activity_id": schedule["activities"][1]["id"]},
    )
    assert add_response.status_code == 409
    delete_response = client.delete(
        f"/api/v1/schedules/{schedule['id']}/commitments/{commitment['id']}"
    )
    assert delete_response.status_code == 409


def test_locked_plan_requires_fixed_reason_for_failure(client, published_budget):
    schedule = _generate(client, published_budget)
    plan = _weekly_plan(client, schedule["id"])
    commitment = _commitment(
        client,
        schedule["id"],
        plan["id"],
        schedule["activities"][0]["id"],
    )
    assert client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/lock"
    ).status_code == 200

    missing_reason = client.patch(
        f"/api/v1/schedules/{schedule['id']}/commitments/{commitment['id']}",
        json={"status": "not_completed"},
    )
    assert missing_reason.status_code == 422

    invalid_reason = client.patch(
        f"/api/v1/schedules/{schedule['id']}/commitments/{commitment['id']}",
        json={"status": "not_completed", "failure_reason": "cualquier_texto"},
    )
    assert invalid_reason.status_code == 422

    recorded = client.patch(
        f"/api/v1/schedules/{schedule['id']}/commitments/{commitment['id']}",
        json={
            "status": "not_completed",
            "failure_reason": "materiales",
            "notes": "Proveedor reprogramó la entrega",
        },
    )
    assert recorded.status_code == 200, recorded.text
    assert recorded.json()["failure_reason"] == "materiales"


def test_ppc_uses_only_completed_and_not_completed_of_locked_plan(
    client, published_budget
):
    schedule = _generate(client, published_budget)
    for number in range(2):
        created = client.post(
            f"/api/v1/schedules/{schedule['id']}/activities",
            json={
                "name": f"Actividad adicional {number + 1}",
                "duration_days": 1,
                "sort_order": number + 3,
            },
        )
        assert created.status_code == 201, created.text
    detail = client.get(f"/api/v1/schedules/{schedule['id']}").json()
    plan = _weekly_plan(client, schedule["id"])
    commitments = [
        _commitment(client, schedule["id"], plan["id"], activity["id"])
        for activity in detail["activities"]
    ]
    assert client.post(
        f"/api/v1/schedules/{schedule['id']}/weekly-plans/{plan['id']}/lock"
    ).status_code == 200
    for commitment in commitments[:3]:
        response = client.patch(
            f"/api/v1/schedules/{schedule['id']}/commitments/{commitment['id']}",
            json={"status": "completed"},
        )
        assert response.status_code == 200, response.text
    failed = client.patch(
        f"/api/v1/schedules/{schedule['id']}/commitments/{commitments[3]['id']}",
        json={"status": "not_completed", "failure_reason": "clima"},
    )
    assert failed.status_code == 200, failed.text
    draft = _weekly_plan(client, schedule["id"], week_start="2026-08-17")
    _commitment(
        client,
        schedule["id"],
        draft["id"],
        detail["activities"][0]["id"],
    )

    response = client.get(f"/api/v1/schedules/{schedule['id']}/ppc")

    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "weekly_plan_id": plan["id"],
            "week_start": "2026-08-10",
            "completed": 3,
            "not_completed": 1,
            "ppc_percent": "75.00",
        }
    ]
