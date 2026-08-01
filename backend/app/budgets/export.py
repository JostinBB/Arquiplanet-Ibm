from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from uuid import UUID

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.apus.models import Apu, ApuComponent, ApuVersion
from app.budgets.models import Budget
from app.projects.models import Project, Unit
from app.resources.models import Resource, ResourcePrice


SHEET_NAMES = ["Resumen", "Presupuesto", "APUs", "Recursos", "Trazabilidad"]
GREEN = "173F35"
COPPER = "B86B3D"
PALE = "E9F0ED"
WHITE = "FFFFFF"
GRID = "CBD5D1"
MONEY_FORMAT = '$#,##0.00'
DECIMAL_FORMAT = "0.000000"


def _dollars(cents: int) -> Decimal:
    return Decimal(cents) / Decimal("100")


def _style_sheet(sheet, title: str, headers: list[str], widths: list[int]) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title_cell = sheet.cell(1, 1, title)
    title_cell.fill = PatternFill("solid", fgColor=GREEN)
    title_cell.font = Font(color=WHITE, bold=True, size=14)
    title_cell.alignment = Alignment(vertical="center")
    sheet.row_dimensions[1].height = 28
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(2, column, header)
        cell.fill = PatternFill("solid", fgColor=COPPER)
        cell.font = Font(color=WHITE, bold=True)
        cell.alignment = Alignment(vertical="center")
        sheet.column_dimensions[get_column_letter(column)].width = widths[column - 1]
    sheet.row_dimensions[2].height = 22
    sheet.freeze_panes = "A3"


def _finish_table(sheet, last_row: int, last_column: int) -> None:
    if last_row >= 3:
        sheet.auto_filter.ref = f"A2:{get_column_letter(last_column)}{last_row}"
        border = Border(bottom=Side(style="thin", color=GRID))
        for row in sheet.iter_rows(min_row=3, max_row=last_row, max_col=last_column):
            for cell in row:
                cell.border = border
                cell.alignment = Alignment(vertical="top", wrap_text=True)


def _load_versions(session: Session, budget: Budget) -> dict[UUID, ApuVersion]:
    version_ids = {
        item.apu_version_id
        for section in budget.sections
        for item in section.items
    }
    if not version_ids:
        return {}
    versions = session.scalars(
        select(ApuVersion)
        .where(ApuVersion.id.in_(version_ids))
        .options(selectinload(ApuVersion.components))
    ).all()
    return {version.id: version for version in versions}


def build_budget_workbook(
    budget: Budget,
    session: Session,
    *,
    exported_at: datetime,
) -> bytes:
    project = session.get(Project, budget.project_id)
    versions = _load_versions(session, budget)
    apus = {
        apu.id: apu
        for apu in session.scalars(
            select(Apu).where(Apu.id.in_({version.apu_id for version in versions.values()}))
        ).all()
    }
    component_list: list[ApuComponent] = [
        component
        for version in versions.values()
        for component in version.components
    ]
    resource_ids = {component.resource_id for component in component_list}
    resources = {
        resource.id: resource
        for resource in session.scalars(select(Resource).where(Resource.id.in_(resource_ids))).all()
    }
    price_ids = {component.resource_price_id for component in component_list}
    prices = {
        price.id: price
        for price in session.scalars(select(ResourcePrice).where(ResourcePrice.id.in_(price_ids))).all()
    }
    unit_ids = {item.unit_id for section in budget.sections for item in section.items}
    unit_ids.update(resource.unit_id for resource in resources.values())
    units = {
        unit.id: unit
        for unit in session.scalars(select(Unit).where(Unit.id.in_(unit_ids))).all()
    }

    workbook = Workbook()
    workbook.remove(workbook.active)
    for name in SHEET_NAMES:
        workbook.create_sheet(name)

    summary = workbook["Resumen"]
    _style_sheet(summary, "Resumen del presupuesto", ["Dato", "Valor"], [28, 42])
    indirect_total = sum(
        adjustment.amount_cents for adjustment in budget.adjustments if adjustment.cost_type == "indirect"
    )
    tax_total = sum(
        adjustment.amount_cents for adjustment in budget.adjustments if adjustment.cost_type == "tax"
    )
    summary_rows = [
        ("Proyecto", f"{project.code} — {project.name}"),
        ("Presupuesto", f"{budget.code} — {budget.name}"),
        ("Revisión", budget.revision_number),
        ("Fecha base", budget.base_date),
        ("Costo directo", _dollars(budget.direct_total_cents)),
        ("Costos indirectos", _dollars(indirect_total)),
        ("Impuestos", _dollars(tax_total)),
        ("Total", _dollars(budget.total_cents)),
    ]
    for row_number, values in enumerate(summary_rows, start=3):
        summary.cell(row_number, 1, values[0])
        summary.cell(row_number, 2, values[1])
        summary.cell(row_number, 1).font = Font(bold=True, color=GREEN)
        if row_number in (7, 8, 9, 10):
            summary.cell(row_number, 2).number_format = MONEY_FORMAT
    summary["B6"].number_format = "yyyy-mm-dd"
    summary["A10"].fill = PatternFill("solid", fgColor=PALE)
    summary["B10"].fill = PatternFill("solid", fgColor=PALE)
    summary["A10"].font = Font(bold=True, color=GREEN)
    summary["B10"].font = Font(bold=True, color=GREEN, size=13)
    summary.auto_filter.ref = "A2:B10"

    budget_sheet = workbook["Presupuesto"]
    _style_sheet(
        budget_sheet,
        "Presupuesto detallado",
        ["Rubro", "Código", "Descripción", "Cantidad", "Unidad", "P. unitario", "Subtotal"],
        [15, 16, 42, 15, 13, 17, 18],
    )
    row_number = 3
    for section in budget.sections:
        for item in section.items:
            budget_sheet.append(
                [
                    section.code,
                    item.code,
                    item.description,
                    item.quantity,
                    units[item.unit_id].symbol,
                    _dollars(item.unit_price_cents),
                    _dollars(item.subtotal_cents),
                    section.classification,
                ]
            )
            budget_sheet.cell(row_number, 1).number_format = "@"
            budget_sheet.cell(row_number, 2).number_format = "@"
            budget_sheet.cell(row_number, 4).number_format = DECIMAL_FORMAT
            budget_sheet.cell(row_number, 6).number_format = MONEY_FORMAT
            budget_sheet.cell(row_number, 7).number_format = MONEY_FORMAT
            row_number += 1
    classification_header = budget_sheet.cell(2, 8, "Clasificación")
    classification_header.fill = PatternFill("solid", fgColor=COPPER)
    classification_header.font = Font(color=WHITE, bold=True)
    classification_header.alignment = Alignment(vertical="center", wrap_text=True)
    budget_sheet.column_dimensions["H"].width = 22
    _finish_table(budget_sheet, row_number - 1, 8)

    apu_sheet = workbook["APUs"]
    _style_sheet(
        apu_sheet,
        "APUs utilizados",
        [
            "APU",
            "Versión",
            "Estado",
            "Recurso",
            "Unidad",
            "Coeficiente",
            "Desperdicio",
            "Rendimiento",
            "Precio recurso",
            "Subtotal",
            "Clasificación",
            "Alcance",
            "APU origen",
            "Cantidad entrada",
            "Costo directo",
            "Tasa indirecta",
            "Costo indirecto",
            "Otros indirectos",
            "Precio unitario completo",
        ],
        [16, 10, 13, 34, 12, 15, 15, 15, 17, 17, 22, 14, 18, 17, 17, 17, 17, 18, 22],
    )
    row_number = 3
    for version in sorted(versions.values(), key=lambda value: (apus[value.apu_id].code, value.version_number)):
        apu = apus[version.apu_id]
        for component in version.components:
            resource = resources[component.resource_id]
            apu_sheet.append(
                [
                    apu.code,
                    version.version_number,
                    version.status,
                    resource.name,
                    units[resource.unit_id].symbol,
                    component.consumption_coefficient,
                    component.waste_rate,
                    component.performance,
                    _dollars(component.unit_price_cents),
                    _dollars(component.subtotal_cents),
                    apu.classification,
                    apu.scope,
                    str(apu.source_apu_id) if apu.source_apu_id else None,
                    component.input_quantity,
                    _dollars(version.direct_cost_cents),
                    version.indirect_rate,
                    _dollars(version.indirect_cost_cents),
                    _dollars(version.other_indirect_cents),
                    _dollars(version.unit_price_cents),
                ]
            )
            apu_sheet.cell(row_number, 1).number_format = "@"
            for column in (6, 7, 8):
                apu_sheet.cell(row_number, column).number_format = DECIMAL_FORMAT
            apu_sheet.cell(row_number, 14).number_format = DECIMAL_FORMAT
            apu_sheet.cell(row_number, 16).number_format = DECIMAL_FORMAT
            apu_sheet.cell(row_number, 13).number_format = "@"
            for column in (9, 10, 15, 17, 18, 19):
                apu_sheet.cell(row_number, column).number_format = MONEY_FORMAT
            row_number += 1
    _finish_table(apu_sheet, row_number - 1, 19)

    resource_sheet = workbook["Recursos"]
    _style_sheet(
        resource_sheet,
        "Recursos y precios aplicados",
        ["Código", "Recurso", "Categoría", "Unidad", "Fuente", "Precio"],
        [16, 34, 18, 12, 28, 17],
    )
    row_number = 3
    for component in sorted(component_list, key=lambda value: resources[value.resource_id].code):
        resource = resources[component.resource_id]
        price = prices[component.resource_price_id]
        resource_sheet.append(
            [
                resource.code,
                resource.name,
                resource.category,
                units[resource.unit_id].symbol,
                price.source,
                _dollars(component.unit_price_cents),
            ]
        )
        resource_sheet.cell(row_number, 1).number_format = "@"
        resource_sheet.cell(row_number, 6).number_format = MONEY_FORMAT
        row_number += 1
    _finish_table(resource_sheet, row_number - 1, 6)

    trace = workbook["Trazabilidad"]
    _style_sheet(trace, "Trazabilidad", ["Campo", "Valor"], [28, 70])
    trace_rows = [
        ("Presupuesto ID", str(budget.id)),
        ("Revisión", budget.revision_number),
        ("Fecha de exportación", exported_at.replace(tzinfo=None)),
        ("Actor", "local-admin"),
        ("Proyecto ID", str(project.id)),
    ]
    for version in versions.values():
        trace_rows.append((f"APU {apus[version.apu_id].code} versión", f"{version.version_number} — {version.id}"))
    for component in component_list:
        trace_rows.append((f"Precio {resources[component.resource_id].code}", str(component.resource_price_id)))
    for row in trace_rows:
        trace.append(row)
    trace["B5"].number_format = "yyyy-mm-dd hh:mm:ss"
    _finish_table(trace, len(trace_rows) + 2, 2)

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def export_filename(project: Project, budget: Budget) -> str:
    return f"{project.code}_{budget.code}_R{budget.revision_number}_{budget.base_date.isoformat()}.xlsx"


def export_timestamp() -> datetime:
    return datetime.now(UTC)
