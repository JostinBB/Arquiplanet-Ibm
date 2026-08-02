from hashlib import sha256
from io import BytesIO
from uuid import UUID

from openpyxl import load_workbook

from app.apus.models import Apu
from app.projects.models import Unit
from app.resources.models import Resource, ResourcePrice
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


def test_selected_apu_export_serializes_external_text_without_formulas(client, session):
    published = create_published_apu(client, classification="preliminares")
    apu = session.get(Apu, UUID(published["id"]))
    component = apu.versions[0].components[0]
    resource = session.get(Resource, component.resource_id)
    price = session.get(ResourcePrice, component.resource_price_id)
    output_unit = session.get(Unit, apu.output_unit_id)
    apu.code = "+APU-CODE"
    apu.name = '=HYPERLINK("https://example.invalid")'
    resource.code = "=RESOURCE-CODE"
    resource.name = "-Resource name"
    price.source = "+Price source"
    output_unit.symbol = "@unit"
    session.commit()

    response = client.post("/api/v1/apus/export.xlsx", json={"apu_ids": [published["id"]]})

    assert response.status_code == 200, response.text
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    index_sheet = workbook.worksheets[0]
    assert index_sheet["B3"].value == "'=HYPERLINK(\"https://example.invalid\")"
    assert index_sheet["C3"].value == "'+APU-CODE"
    assert workbook["APUs"]["H3"].value == "'@unit"
    assert workbook["Recursos"]["C3"].value == "'=RESOURCE-CODE"
    assert workbook["Recursos"]["D3"].value == "'-Resource name"
    assert workbook["Recursos"]["L3"].value == "'+Price source"
    assert all(
        cell.data_type != "f"
        for worksheet in workbook.worksheets
        for row in worksheet.iter_rows()
        for cell in row
    )


def test_selected_apu_export_describes_category_specific_component_calculation(client, session):
    equipment_apu = create_published_apu(client, classification="preliminares")
    transport_apu = create_published_apu(client, classification="acabados")
    equipment = session.get(Apu, UUID(equipment_apu["id"]))
    equipment_component = equipment.versions[0].components[0]
    session.get(Resource, equipment_component.resource_id).category = "equipment"
    equipment_component.input_quantity = 3
    equipment_component.performance = 2
    equipment_component.consumption_coefficient = 6
    transport = session.get(Apu, UUID(transport_apu["id"]))
    session.get(Resource, transport.versions[0].components[0].resource_id).category = "transport"
    session.commit()

    response = client.post(
        "/api/v1/apus/export.xlsx",
        json={"apu_ids": [equipment_apu["id"], transport_apu["id"]]},
    )

    assert response.status_code == 200, response.text
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    descriptions = {
        row[4].value: row[13].value
        for row in workbook["Recursos"].iter_rows(min_row=3, max_col=14)
    }
    assert descriptions["equipment"] == (
        "Coeficiente efectivo = cantidad de entrada × rendimiento; subtotal = coeficiente efectivo "
        "× (1 + desperdicio) × precio del recurso"
    )
    assert descriptions["transport"] == (
        "Subtotal = cantidad de entrada × (1 + desperdicio) × precio del recurso"
    )
