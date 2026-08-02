from hashlib import sha256
from io import BytesIO
from uuid import UUID

from openpyxl import load_workbook

from app.apus.models import Apu, ApuVersion
from app.budgets.models import Budget
from app.projects.models import Project, Unit
from app.resources.models import Resource, ResourcePrice
from tests.test_budgets import create_budget_with_item


def create_published_budget(client) -> dict:
    budget, _ = create_budget_with_item(client)
    response = client.post(
        f"/api/v1/budgets/{budget['id']}/publish",
        json={"row_version": budget["row_version"], "reason": "Listo para exportar"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_export_contains_official_values_and_traceability(client):
    budget = create_published_budget(client)

    response = client.get(f"/api/v1/budgets/{budget['id']}/export.xlsx")

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "PRJ-001_PRES-001_R1_2026-07-31.xlsx" in response.headers["content-disposition"]

    workbook = load_workbook(BytesIO(response.content), data_only=False)
    assert workbook.sheetnames == ["Resumen", "Presupuesto", "APUs", "Recursos", "Trazabilidad"]
    assert workbook["Resumen"]["B8"].value == 0
    assert workbook["Resumen"]["B9"].value == 0
    assert workbook["Resumen"]["B10"].value == 164.43
    assert workbook["Presupuesto"]["F3"].value == 65.77
    assert workbook["Presupuesto"]["G3"].value == 164.43
    assert workbook["Presupuesto"]["A3"].number_format == "@"
    assert workbook["Presupuesto"]["B3"].number_format == "@"
    assert workbook["Presupuesto"]["A3"].data_type == "s"
    assert workbook["Presupuesto"]["B3"].data_type == "s"
    assert workbook["APUs"]["J3"].value == 65.77
    assert workbook["Presupuesto"]["H2"].value == "Clasificaci" + chr(243) + "n"
    assert workbook["Presupuesto"]["H3"].value == "cimentacion"
    assert "A1:H1" in {str(merged) for merged in workbook["Presupuesto"].merged_cells.ranges}
    assert workbook["Presupuesto"]["H2"].fill.fgColor.rgb == workbook["Presupuesto"]["G2"].fill.fgColor.rgb
    assert workbook["APUs"]["S2"].value == "Precio unitario completo"
    assert workbook["APUs"]["S3"].value == 65.77
    assert workbook["Recursos"]["F3"].value == 8.7
    assert workbook["Trazabilidad"]["B6"].value == "local-admin"
    assert workbook["Presupuesto"].freeze_panes == "A3"
    assert workbook["Presupuesto"].auto_filter.ref == "A2:H3"
    assert all(
        cell.data_type != "f"
        for worksheet in workbook.worksheets
        for row in worksheet.iter_rows()
        for cell in row
    )

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "budget", "entity_id": budget["id"], "action": "export"},
    ).json()
    assert len(events) == 1
    assert events[0]["after"]["sha256"] == sha256(response.content).hexdigest()
    assert events[0]["after"]["filename"] == "PRJ-001_PRES-001_R1_2026-07-31.xlsx"


def test_budget_export_serializes_external_text_without_formulas(client, session):
    published = create_published_budget(client)
    budget = session.get(Budget, UUID(published["id"]))
    section = budget.sections[0]
    item = section.items[0]
    project = session.get(Project, budget.project_id)
    version = session.get(ApuVersion, item.apu_version_id)
    apu = session.get(Apu, version.apu_id)
    component = version.components[0]
    resource = session.get(Resource, component.resource_id)
    price = session.get(ResourcePrice, component.resource_price_id)
    unit = session.get(Unit, item.unit_id)
    project.code = "=PROJECT"
    project.name = "+Project name"
    budget.code = "-BUDGET"
    budget.name = "@Budget name"
    section.code = "=SECTION"
    item.code = "+ITEM"
    item.description = "=2+2"
    apu.code = "@APU"
    resource.code = "=RESOURCE"
    resource.name = "-Resource name"
    price.source = "+Price source"
    unit.symbol = "@unit"
    session.commit()

    response = client.get(f"/api/v1/budgets/{published['id']}/export.xlsx")

    assert response.status_code == 200, response.text
    workbook = load_workbook(BytesIO(response.content), data_only=False)
    assert workbook["Resumen"]["B3"].value.startswith("'=")
    assert workbook["Resumen"]["B4"].value.startswith("'-")
    assert workbook["Presupuesto"]["A3"].value == "'=SECTION"
    assert workbook["Presupuesto"]["B3"].value == "'+ITEM"
    assert workbook["Presupuesto"]["C3"].value == "'=2+2"
    assert workbook["Presupuesto"]["E3"].value == "'@unit"
    assert workbook["APUs"]["A3"].value == "'@APU"
    assert workbook["APUs"]["D3"].value == "'-Resource name"
    assert workbook["Recursos"]["A3"].value == "'=RESOURCE"
    assert workbook["Recursos"]["E3"].value == "'+Price source"
    assert all(
        cell.data_type != "f"
        for worksheet in workbook.worksheets
        for row in worksheet.iter_rows()
        for cell in row
    )
