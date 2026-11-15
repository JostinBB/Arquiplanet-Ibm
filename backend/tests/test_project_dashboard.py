import ast
from pathlib import Path

from tests.test_execution import daily_payload, planned_project  # noqa: F401
from tests.test_project_onboarding import foundation_catalog  # noqa: F401


def test_dashboard_explains_missing_sources(client, foundation_catalog):
    payload = {**foundation_catalog, "template_id": None, "name": "Obra sin plan"}
    response = client.post("/api/v1/projects/onboard", json=payload)
    assert response.status_code == 201, response.text
    project = response.json()["project"]

    dashboard = client.get(
        f"/api/v1/projects/{project['id']}/dashboard",
        params={"as_of": "2026-08-09"},
    )

    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["budget_total_cents"] is None
    assert body["physical_progress_percent"] is None
    assert body["economic_progress_percent"] is None
    assert body["upcoming_activities"] == []
    assert "BUDGET_MISSING" in body["warning_codes"]
    assert "SCHEDULE_MISSING" in body["warning_codes"]


def test_dashboard_returns_only_real_schedule_and_budget_metrics(
    client, planned_project
):
    dashboard = client.get(
        f"/api/v1/projects/{planned_project.project_id}/dashboard",
        params={"as_of": "2026-08-05"},
    )

    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["budget_total_cents"] == 100_000
    assert body["planned_start"] == "2026-08-03"
    assert body["forecast_finish"]
    assert body["delay_days"] is None
    assert body["physical_progress_percent"] == "0.000000"
    assert body["economic_progress_percent"] == "0.000000"
    assert 0 < len(body["upcoming_activities"]) <= 5
    assert "BASELINE_MISSING" in body["warning_codes"]


def test_dashboard_reuses_published_execution_for_progress_and_cost(
    client, planned_project
):
    baseline = client.post(
        f"/api/v1/schedules/{planned_project.schedule_id}/baselines",
        json={"name": "Línea base contractual", "reason": "Aprobación inicial"},
    )
    assert baseline.status_code == 201, baseline.text
    report = client.post(
        "/api/v1/daily-reports", json=daily_payload(planned_project)
    ).json()
    assert client.post(f"/api/v1/daily-reports/{report['id']}/publish").status_code == 200

    dashboard = client.get(
        f"/api/v1/projects/{planned_project.project_id}/dashboard",
        params={"as_of": "2026-08-05"},
    )

    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["physical_progress_percent"] == "20.000000"
    assert body["economic_progress_percent"] == "2.500000"
    assert body["delay_days"] == 4
    assert "BASELINE_MISSING" not in body["warning_codes"]


def test_dashboard_composition_is_read_only():
    tree = ast.parse(Path("app/projects/dashboard.py").read_text(encoding="utf-8"))
    forbidden = {"add", "delete", "commit", "flush"}
    called_methods = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert called_methods.isdisjoint(forbidden)
