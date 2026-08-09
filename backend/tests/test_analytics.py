import ast
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.inventory.models import InventoryMovement

from tests.test_execution import daily_payload, planned_project  # noqa: F401
from tests.test_inventory import create_and_post, inventory_seed  # noqa: F401


def _published_analytical_project(client, planned_project):
    baseline_response = client.post(
        f"/api/v1/schedules/{planned_project.schedule_id}/baselines",
        json={"name": "Línea base contractual", "reason": "Aprobación inicial"},
    )
    assert baseline_response.status_code == 201, baseline_response.text
    report = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()
    published = client.post(f"/api/v1/daily-reports/{report['id']}/publish")
    assert published.status_code == 200, published.text
    return baseline_response.json()


def test_overview_combines_plan_execution_and_manual_cost(client, planned_project):
    baseline = _published_analytical_project(client, planned_project)

    response = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/overview",
        params={"status_date": "2026-08-05"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["formula_version"] == "1.0"
    assert body["baseline_id"] == baseline["id"]
    assert body["earned_value"]["bac_cents"] == 100_000
    assert body["earned_value"]["pv_cents"] == 60_000
    assert body["earned_value"]["ev_cents"] == 20_000
    assert body["earned_value"]["ac_cents"] == 2_500
    assert body["earned_value"]["spi"] == "0.333333"
    assert body["earned_value"]["cpi"] == "8.000000"
    assert body["physical_percent"] == "20.000000"


def test_curve_and_alerts_are_explainable_and_reference_source_records(
    client, planned_project
):
    _published_analytical_project(client, planned_project)

    curve = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/s-curve",
        params={"status_date": "2026-08-05", "bucket": "week"},
    )
    alerts = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/alerts",
        params={"status_date": "2026-08-05"},
    )

    assert curve.status_code == 200, curve.text
    assert curve.json()["points"]
    assert {"on_date", "pv_cents", "ev_cents", "ac_cents"} <= set(
        curve.json()["points"][0]
    )
    assert alerts.status_code == 200, alerts.text
    assert any(alert["code"] == "SCHEDULE_PERFORMANCE_LOW" for alert in alerts.json())


def test_missing_baseline_returns_warning_instead_of_inventing_plan(client, planned_project):
    response = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/overview",
        params={"status_date": "2026-08-05"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["baseline_id"] is None
    assert body["earned_value"]["spi"] is None
    assert "BASELINE_REQUIRED_FOR_PLANNED_VALUE" in {
        warning["code"] for warning in body["warnings"]
    }


def test_analytics_service_has_no_session_mutation_calls():
    tree = ast.parse(Path("app/analytics/service.py").read_text(encoding="utf-8"))
    forbidden = {"add", "delete", "commit", "flush"}
    called_methods = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert called_methods.isdisjoint(forbidden)


def test_material_actual_cost_comes_from_frozen_inventory_valuation(
    client, planned_project, inventory_seed
):
    _published_analytical_project(client, planned_project)
    create_and_post(
        client,
        "receipt",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "10.000000",
            "unit_cost_cents": 500,
        }],
    )
    create_and_post(
        client,
        "consumption",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "budget_item_id": planned_project.budget_item_id,
            "quantity_delta": "-2.000000",
        }],
        project_id=planned_project.project_id,
    )

    body = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/overview",
        params={"status_date": "2026-08-05"},
    ).json()

    assert body["earned_value"]["ac_cents"] == 3_500


def test_missing_historical_material_value_is_warned_not_invented(
    client, session, planned_project, inventory_seed
):
    _published_analytical_project(client, planned_project)
    create_and_post(
        client,
        "receipt",
        [{"warehouse_id": inventory_seed.site_id, "resource_id": inventory_seed.material_id, "quantity_delta": "2.000000", "unit_cost_cents": 500}],
    )
    create_and_post(
        client,
        "consumption",
        [{"warehouse_id": inventory_seed.site_id, "resource_id": inventory_seed.material_id, "budget_item_id": planned_project.budget_item_id, "quantity_delta": "-1.000000"}],
        project_id=planned_project.project_id,
    )
    movement = session.scalar(
        select(InventoryMovement).where(
                InventoryMovement.budget_item_id == UUID(planned_project.budget_item_id)
        )
    )
    movement.total_cost_cents = None
    session.commit()

    body = client.get(
        f"/api/v1/analytics/projects/{planned_project.project_id}/overview",
        params={"status_date": "2026-08-05"},
    ).json()
    assert "MATERIAL_COST_MISSING" in {item["code"] for item in body["warnings"]}
