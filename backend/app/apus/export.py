from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from uuid import UUID

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.apus.models import Apu, ApuVersion
from app.core.excel import safe_excel_row
from app.core.errors import DomainError
from app.projects.models import Unit
from app.resources.models import Resource, ResourcePrice


SHEET_NAMES = ["Índice", "APUs", "Recursos", "Trazabilidad"]
GREEN, COPPER, WHITE, GRID = "173F35", "B86B3D", "FFFFFF", "CBD5D1"
MONEY_FORMAT = '$#,##0.00'
DECIMAL_FORMAT = "0.000000"


def _dollars(cents: int) -> Decimal:
    return Decimal(cents) / Decimal("100")


def _calculation_description(category: str) -> str:
    if category in {"equipment", "labor"}:
        return (
            "Coeficiente efectivo = cantidad de entrada × rendimiento; subtotal = "
            "coeficiente efectivo × (1 + desperdicio) × precio del recurso"
        )
    return "Subtotal = cantidad de entrada × (1 + desperdicio) × precio del recurso"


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
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(column)].width = widths[column - 1]
    sheet.row_dimensions[2].height = 30
    sheet.freeze_panes = "A3"


def _finish_table(sheet, last_row: int, last_column: int) -> None:
    if last_row < 3:
        return
    sheet.auto_filter.ref = f"A2:{get_column_letter(last_column)}{last_row}"
    border = Border(bottom=Side(style="thin", color=GRID))
    for row in sheet.iter_rows(min_row=3, max_row=last_row, max_col=last_column):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _published_versions(session: Session, apu_ids: list[UUID]) -> list[tuple[Apu, ApuVersion]]:
    apus = list(
        session.scalars(
            select(Apu)
            .where(Apu.id.in_(apu_ids), Apu.archived_at.is_(None))
            .options(selectinload(Apu.versions).selectinload(ApuVersion.components))
        ).all()
    )
    by_id = {apu.id: apu for apu in apus}
    if any(apu_id not in by_id for apu_id in apu_ids):
        raise DomainError("APU_NOT_FOUND", "No se encontraron todos los APUs seleccionados.", status_code=404, field="apu_ids")

    selected: list[tuple[Apu, ApuVersion]] = []
    for apu_id in apu_ids:
        apu = by_id[apu_id]
        published = [version for version in apu.versions if version.status == "published"]
        if not published:
            raise DomainError("APU_VERSION_NOT_PUBLISHED", "Solo se pueden exportar APUs con una versión publicada.", status_code=409, field="apu_ids")
        selected.append((apu, max(published, key=lambda version: version.version_number)))
    return sorted(selected, key=lambda value: (value[0].classification or "", value[0].code, value[0].id.hex))


def build_selected_apu_workbook(session: Session, apu_ids: list[UUID], *, exported_at: datetime) -> bytes:
    selected = _published_versions(session, apu_ids)
    components = [component for _, version in selected for component in version.components]
    resource_ids = {component.resource_id for component in components}
    price_ids = {component.resource_price_id for component in components}
    unit_ids = {apu.output_unit_id for apu, _ in selected}
    resources = {resource.id: resource for resource in session.scalars(select(Resource).where(Resource.id.in_(resource_ids))).all()}
    prices = {price.id: price for price in session.scalars(select(ResourcePrice).where(ResourcePrice.id.in_(price_ids))).all()}
    unit_ids.update(resource.unit_id for resource in resources.values())
    units = {unit.id: unit for unit in session.scalars(select(Unit).where(Unit.id.in_(unit_ids))).all()}
    source_ids = {apu.source_apu_id for apu, _ in selected if apu.source_apu_id is not None}
    sources = {source.id: source for source in session.scalars(select(Apu).where(Apu.id.in_(source_ids))).all()}

    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet_name in SHEET_NAMES:
        workbook.create_sheet(sheet_name)

    index = workbook["Índice"]
    _style_sheet(index, "Índice de APUs seleccionados", ["N.º", "APU", "Código", "Clasificación", "Alcance", "Versión", "Precio unitario"], [8, 40, 18, 24, 14, 12, 18])
    for row_number, (apu, version) in enumerate(selected, start=3):
        index.append(safe_excel_row([row_number - 2, apu.name, apu.code, apu.classification, apu.scope, version.version_number, _dollars(version.unit_price_cents)]))
        index.cell(row_number, 3).number_format = "@"
        index.cell(row_number, 7).number_format = MONEY_FORMAT
    _finish_table(index, len(selected) + 2, 7)

    apu_sheet = workbook["APUs"]
    _style_sheet(apu_sheet, "Precios unitarios APU congelados", ["Código", "APU", "Clasificación", "Alcance", "APU origen", "Versión", "Estado", "Unidad", "Costo directo", "Indirectos", "Otros indirectos", "Precio unitario"], [16, 38, 23, 14, 18, 12, 14, 12, 17, 17, 18, 19])
    for row_number, (apu, version) in enumerate(selected, start=3):
        source_code = sources[apu.source_apu_id].code if apu.source_apu_id else None
        apu_sheet.append(safe_excel_row([apu.code, apu.name, apu.classification, apu.scope, source_code, version.version_number, version.status, units[apu.output_unit_id].symbol, _dollars(version.direct_cost_cents), _dollars(version.indirect_cost_cents), _dollars(version.other_indirect_cents), _dollars(version.unit_price_cents)]))
        for column in (1, 5):
            apu_sheet.cell(row_number, column).number_format = "@"
        for column in (9, 10, 11, 12):
            apu_sheet.cell(row_number, column).number_format = MONEY_FORMAT
    _finish_table(apu_sheet, len(selected) + 2, 12)

    resource_sheet = workbook["Recursos"]
    _style_sheet(resource_sheet, "Componentes y precios congelados", ["APU", "Versión", "Código recurso", "Recurso", "Categoría", "Cantidad entrada", "Coeficiente", "Desperdicio", "Rendimiento", "Precio recurso", "Subtotal", "Fuente de precio", "ID precio", "Descripción de cálculo"], [16, 12, 16, 32, 18, 17, 15, 15, 15, 17, 17, 28, 38, 42])
    resource_row = 3
    for apu, version in selected:
        for component in version.components:
            resource, price = resources[component.resource_id], prices[component.resource_price_id]
            resource_sheet.append(safe_excel_row([apu.code, version.version_number, resource.code, resource.name, resource.category, component.input_quantity, component.consumption_coefficient, component.waste_rate, component.performance, _dollars(component.unit_price_cents), _dollars(component.subtotal_cents), price.source, str(price.id), _calculation_description(resource.category)]))
            for column in (1, 3, 13):
                resource_sheet.cell(resource_row, column).number_format = "@"
            for column in (6, 7, 8, 9):
                resource_sheet.cell(resource_row, column).number_format = DECIMAL_FORMAT
            for column in (10, 11):
                resource_sheet.cell(resource_row, column).number_format = MONEY_FORMAT
            resource_row += 1
    _finish_table(resource_sheet, resource_row - 1, 14)

    trace = workbook["Trazabilidad"]
    _style_sheet(trace, "Trazabilidad de exportación", ["Campo", "Valor"], [28, 85])
    trace_rows = [("Fecha de exportación", exported_at.replace(tzinfo=None)), ("Actor", "local-admin"), ("APUs seleccionados", ", ".join(str(apu.id) for apu, _ in selected))]
    for apu, version in selected:
        trace_rows.extend([(f"APU {apu.code} ID", str(apu.id)), (f"APU {apu.code} versión", f"{version.version_number} — {version.id}"), (f"APU {apu.code} fecha base", version.base_date)])
    for row_number, row in enumerate(trace_rows, start=3):
        trace.append(safe_excel_row(row))
        trace.cell(row_number, 1).font = Font(bold=True, color=GREEN)
        if row[0] == "Fecha de exportación":
            trace.cell(row_number, 2).number_format = "yyyy-mm-dd hh:mm:ss"
        if row[0].endswith("fecha base"):
            trace.cell(row_number, 2).number_format = "yyyy-mm-dd"
    _finish_table(trace, len(trace_rows) + 2, 2)

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def export_filename(exported_at: datetime) -> str:
    return f"APUS_SELECCIONADOS_{exported_at.date().isoformat()}.xlsx"


def export_timestamp() -> datetime:
    return datetime.now(UTC)
