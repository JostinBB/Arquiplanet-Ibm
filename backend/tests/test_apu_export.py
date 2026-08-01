from hashlib import sha256
from io import BytesIO

from openpyxl import load_workbook

from tests.test_apu_library import create_published_apu
from tests.test_resources import create_unit


def test_selected_apu_export_contains_only_requested_models(client):
    first = create_published_apu(client, classification="preliminares")
    second = create_published_apu(client, classification="acabados")

    response = client.post("/api/v1/apus/export.xlsx", json={"apu_ids": [first["id"]]})

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "APUS_SELECCIONADOS_" in response.headers["content-disposition"]
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    assert workbook.sheetnames == ["Índice", "APUs", "Recursos", "Trazabilidad"]
    names = [cell.value for cell in workbook["Índice"]["B"]]
    assert first["name"] in names
    assert second["name"] not in names
    assert workbook["APUs"]["L3"].value == first["versions"][0]["unit_price_cents"] / 100
    assert workbook["APUs"]["I3"].number_format == "$#,##0.00"
    assert workbook["Recursos"]["F3"].number_format == "0.000000"
    assert workbook["APUs"].freeze_panes == "A3"
    assert all(
        cell.data_type != "f"
        for worksheet in workbook.worksheets
        for row in worksheet.iter_rows()
        for cell in row
    )

    events = client.get("/api/v1/audit", params={"action": "export"}).json()
    export_event = next(event for event in events if event["entity_type"] == "apu")
    assert export_event["after"]["sha256"] == sha256(response.content).hexdigest()
    assert export_event["after"]["selected_apu_ids"] == [first["id"]]
    assert export_event["after"]["filename"].startswith("APUS_SELECCIONADOS_")
    assert export_event["actor"] == "local-admin"


def test_selected_apu_export_requires_published_versions(client):
    output_unit = create_unit(client, code="export-draft-output")
    draft = client.post(
        "/api/v1/apus",
        json={
            "name": "APU no publicado",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": "preliminares",
        },
    ).json()

    response = client.post("/api/v1/apus/export.xlsx", json={"apu_ids": [draft["id"]]})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "APU_VERSION_NOT_PUBLISHED"
