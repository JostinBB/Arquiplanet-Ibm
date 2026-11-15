from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apus.models import Apu, ApuComponent, ApuVersion
from app.budgets import repository as budget_repository
from app.budgets.models import Budget, BudgetAdjustment, BudgetItem, BudgetSection
from app.core.audit import write_audit_event
from app.core.catalogs import WORK_CLASSIFICATIONS, work_classification
from app.core.codes import next_number
from app.core.database import SessionLocal
from app.core.models import ExternalReference
from app.costs.calculator import item_total, percentage_total
from app.costs.money import require_safe_cents, round_cents
from app.projects.models import Project, Unit
from app.resources.models import Resource, ResourcePrice
from app.locations import repository as location_repository


REFERENCE_SYSTEM = "arquiplanet.reference_excel"
MONEY_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.000001")
APU_REFERENCE = re.compile(r"(?:'APUS'|APUS)!\$?F\$?(\d+)", re.IGNORECASE)
FORMULA_ERROR = re.compile(r"^#(?:REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|NULL!)$", re.IGNORECASE)


@dataclass(frozen=True)
class ImportDiagnostic:
    level: Literal["warning", "error"]
    code: str
    message: str
    cell: str


@dataclass(frozen=True)
class ParsedBudgetItem:
    source_row: int
    code: str
    description: str
    unit: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    line_total_cents: int
    apu_source_row: int | None
    total_cell: str


@dataclass(frozen=True)
class ParsedBudgetSection:
    source_row: int
    classification: str
    label: str
    total_cents: int
    total_cell: str
    items: tuple[ParsedBudgetItem, ...]


@dataclass(frozen=True)
class ParsedAdjustment:
    label: str
    rate: Decimal
    amount_cents: int
    source_cell: str


@dataclass(frozen=True)
class ParsedApuComponent:
    source_row: int
    name: str
    category: Literal["equipment", "labor", "material", "transport"]
    unit: str
    quantity: Decimal
    effective_coefficient: Decimal
    unit_price: Decimal
    performance: Decimal | None
    subtotal_cents: int


@dataclass(frozen=True)
class ParsedApu:
    source_row: int
    name: str
    unit: str
    direct_cost_cents: int
    indirect_rate: Decimal
    other_indirect_cents: int
    unit_price_cents: int
    components: tuple[ParsedApuComponent, ...]


@dataclass(frozen=True)
class ParsedUnavailableApu:
    source_row: int
    source_name: str
    source_direct_cost_cents: int
    component_subtotal_cents: int
    indirect_rate: Decimal
    other_indirect_cents: int
    source_complete_price_cents: int
    expected_complete_price_cents: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ParsedReferenceBudget:
    source_name: str
    source_date: date
    sections: tuple[ParsedBudgetSection, ...]
    adjustment: ParsedAdjustment
    apus: tuple[ParsedApu, ...]
    unavailable_apus: tuple[ParsedUnavailableApu, ...]
    direct_total_cents: int
    total_cents: int
    diagnostics: tuple[ImportDiagnostic, ...]


class ReferenceImportError(ValueError):
    def __init__(self, message: str, diagnostics: tuple[ImportDiagnostic, ...] = ()):
        super().__init__(message)
        self.diagnostics = diagnostics


def _normalized_label(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    plain = "".join(character for character in text if not unicodedata.combining(character))
    return " ".join(plain.upper().split())


CLASSIFICATION_BY_LABEL = {
    _normalized_label(label): classification
    for classification, (label, _prefix) in WORK_CLASSIFICATIONS.items()
}


def _decimal_value(value: object, cell: str, diagnostics: list[ImportDiagnostic]) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, str) and FORMULA_ERROR.match(value.strip()):
        diagnostics.append(ImportDiagnostic("error", "FORMULA_ERROR", f"Excel devolvió {value}.", cell))
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        diagnostics.append(ImportDiagnostic("error", "INVALID_NUMBER", f"Valor numérico inválido: {value!r}.", cell))
        return None


def _cents(value: Decimal) -> int:
    return round_cents(value * 100)


def _formula_reference(formula: object) -> int | None:
    if not isinstance(formula, str) or not formula.startswith("="):
        return None
    match = APU_REFERENCE.search(formula)
    return int(match.group(1)) if match else None


def _difference_error(cell: str, expected_cents: int, actual_cents: int) -> ImportDiagnostic:
    return ImportDiagnostic(
        "error",
        "RECONCILIATION_MISMATCH",
        f"{cell} difiere por {actual_cents - expected_cents} centavos (fuente {expected_cents}, calculado {actual_cents}).",
        cell,
    )


def _unavailable_apu(
    apu: ParsedApu,
    diagnostics: list[ImportDiagnostic],
) -> ParsedUnavailableApu | None:
    component_subtotal_cents = sum(component.subtotal_cents for component in apu.components)
    expected_complete_price_cents = (
        apu.direct_cost_cents
        + percentage_total(apu.direct_cost_cents, apu.indirect_rate)
        + apu.other_indirect_cents
    )
    reasons: list[str] = []
    cell = f"APUS!F{apu.source_row}"
    if FORMULA_ERROR.fullmatch(apu.name.strip()):
        reasons.append("APU_TEXT_IDENTITY_INVALID")
        diagnostics.append(ImportDiagnostic(
            "warning",
            "APU_TEXT_IDENTITY_INVALID",
            f"El bloque detallado usa {apu.name!r} como identidad de texto; se importará solo el precio de la partida.",
            cell,
        ))
    component_variance_cents = component_subtotal_cents - apu.direct_cost_cents
    if abs(component_variance_cents) > 1:
        reasons.append("APU_COMPONENT_TOTAL_MISMATCH")
        diagnostics.append(ImportDiagnostic(
            "warning",
            "APU_COMPONENT_TOTAL_MISMATCH",
            f"Los componentes difieren del costo directo fuente por {component_variance_cents} centavos; se importará solo el precio de la partida.",
            cell,
        ))
    complete_price_variance_cents = apu.unit_price_cents - expected_complete_price_cents
    if abs(complete_price_variance_cents) > 1:
        reasons.append("APU_COMPLETE_PRICE_MISMATCH")
        diagnostics.append(ImportDiagnostic(
            "warning",
            "APU_COMPLETE_PRICE_MISMATCH",
            f"El precio completo difiere del costo directo más indirectos por {complete_price_variance_cents} centavos; se importará solo el precio de la partida.",
            cell,
        ))
    if not reasons:
        return None
    return ParsedUnavailableApu(
        source_row=apu.source_row,
        source_name=apu.name,
        source_direct_cost_cents=apu.direct_cost_cents,
        component_subtotal_cents=component_subtotal_cents,
        indirect_rate=apu.indirect_rate,
        other_indirect_cents=apu.other_indirect_cents,
        source_complete_price_cents=apu.unit_price_cents,
        expected_complete_price_cents=expected_complete_price_cents,
        reasons=tuple(reasons),
    )


APU_CATEGORY_MARKERS = {
    "EQUIPOS": "equipment",
    "MANO DE OBRA": "labor",
    "MATERIALES": "material",
    "TRANSPORTE": "transport",
}


def _parse_apu_block(sheet, offered_row: int, diagnostics: list[ImportDiagnostic]) -> ParsedApu | None:
    if _normalized_label(sheet.cell(offered_row, 3).value) != "VALOR OFERTADO":
        return None
    start = next(
        (row for row in range(offered_row, max(0, offered_row - 55), -1) if _normalized_label(sheet.cell(row, 1).value) == "ANALISIS DE PRECIOS UNITARIOS"),
        None,
    )
    if start is None:
        return None
    name = ""
    output_unit = "u"
    current_category: str | None = None
    components: list[ParsedApuComponent] = []
    direct_cost = Decimal("0")
    indirect_rate = Decimal("0")
    other_indirects = Decimal("0")
    for row in range(start + 1, offered_row + 1):
        first = sheet.cell(row, 1).value
        third = sheet.cell(row, 3).value
        marker = APU_CATEGORY_MARKERS.get(_normalized_label(first))
        if marker:
            current_category = marker
            continue
        if _normalized_label(sheet.cell(row, 5).value) == "UNIDAD:":
            name = str(first or "").strip()
            output_unit = str(sheet.cell(row, 6).value or "u").strip()
            continue
        third_label = _normalized_label(third)
        if third_label.startswith("TOTAL COSTO DIRECTO"):
            direct_cost = _decimal_value(sheet.cell(row, 6).value, f"APUS!F{row}", diagnostics) or Decimal("0")
            continue
        if third_label == "INDIRECTOS Y UTILIDADES":
            indirect_rate = (_decimal_value(sheet.cell(row, 5).value, f"APUS!E{row}", diagnostics) or Decimal("0")).quantize(RATE_QUANTUM)
            continue
        if third_label == "OTROS INDIRECTOS":
            other_indirects = _decimal_value(sheet.cell(row, 6).value, f"APUS!F{row}", diagnostics) or Decimal("0")
            continue
        if current_category is None or not isinstance(first, str) or not first.strip():
            continue
        normalized_first = _normalized_label(first)
        if normalized_first == "DESCRIPCION" or normalized_first.startswith("SUBTOTAL DE"):
            continue
        if current_category in {"equipment", "labor"}:
            raw_quantity = sheet.cell(row, 2).value
            if isinstance(raw_quantity, str) and "%MO" in raw_quantity.upper():
                quantity = Decimal("1")
                diagnostics.append(ImportDiagnostic(
                    "warning",
                    "DERIVED_EQUIPMENT_RATE",
                    "El coeficiente histórico se deriva del subtotal porque la cantidad está expresada como porcentaje de mano de obra.",
                    f"APUS!B{row}",
                ))
            else:
                quantity = _decimal_value(raw_quantity, f"APUS!B{row}", diagnostics)
            unit_price = _decimal_value(sheet.cell(row, 3).value, f"APUS!C{row}", diagnostics)
            performance = _decimal_value(sheet.cell(row, 5).value, f"APUS!E{row}", diagnostics)
            unit = "h"
        else:
            quantity = _decimal_value(sheet.cell(row, 4).value, f"APUS!D{row}", diagnostics)
            unit_price = _decimal_value(sheet.cell(row, 5).value, f"APUS!E{row}", diagnostics)
            performance = None
            unit = str(sheet.cell(row, 3).value or "u").strip()
        subtotal = _decimal_value(sheet.cell(row, 6).value, f"APUS!F{row}", diagnostics)
        if quantity is None or unit_price is None or subtotal is None or quantity <= 0:
            continue
        coefficient = quantity
        if unit_price != 0:
            coefficient = (subtotal / unit_price).quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)
        components.append(ParsedApuComponent(
            source_row=row,
            name=first.strip(),
            category=current_category,  # type: ignore[arg-type]
            unit=unit,
            quantity=quantity.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP),
            effective_coefficient=coefficient,
            unit_price=unit_price,
            performance=performance.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP) if performance is not None else None,
            subtotal_cents=_cents(subtotal),
        ))
    if not components:
        return None
    offered_value = _decimal_value(sheet.cell(offered_row, 6).value, f"APUS!F{offered_row}", diagnostics) or Decimal("0")
    return ParsedApu(
        source_row=offered_row,
        name=name or f"APU fila {offered_row}",
        unit=output_unit,
        direct_cost_cents=_cents(direct_cost),
        indirect_rate=indirect_rate,
        other_indirect_cents=_cents(other_indirects),
        unit_price_cents=_cents(offered_value),
        components=tuple(components),
    )


def parse_reference_budget(workbook_path: str | Path) -> ParsedReferenceBudget:
    path = Path(workbook_path)
    # Normal mode gives constant-time random access while walking referenced APU blocks.
    # The workbooks are never saved, so the source remains immutable.
    formulas = load_workbook(path, data_only=False, read_only=False)
    values = load_workbook(path, data_only=True, read_only=False)
    diagnostics: list[ImportDiagnostic] = []
    try:
        formula_sheet = formulas["PRESUPUESTO"]
        value_sheet = values["PRESUPUESTO"]
        source_timestamp = formulas.properties.modified or formulas.properties.created
        source_date = source_timestamp.date() if source_timestamp else date.fromtimestamp(path.stat().st_mtime)
        section_rows: list[dict[str, object]] = []
        current: dict[str, object] | None = None

        for row in range(8, 102):
            item_number = value_sheet.cell(row, 1).value
            description = value_sheet.cell(row, 2).value
            classification = CLASSIFICATION_BY_LABEL.get(_normalized_label(description)) if item_number is None else None
            if classification:
                section_total = _decimal_value(value_sheet.cell(row, 6).value, f"F{row}", diagnostics) or Decimal("0")
                current = {
                    "source_row": row,
                    "classification": classification,
                    "label": WORK_CLASSIFICATIONS[classification][0],
                    "total_cents": _cents(section_total),
                    "total_cell": f"F{row}",
                    "items": [],
                }
                section_rows.append(current)
                continue
            if not isinstance(item_number, (int, float, Decimal)):
                continue
            if current is None:
                diagnostics.append(ImportDiagnostic("error", "ITEM_WITHOUT_SECTION", "Partida fuera de una sección oficial.", f"A{row}"))
                continue

            quantity = _decimal_value(value_sheet.cell(row, 4).value, f"D{row}", diagnostics)
            if quantity is None:
                quantity = Decimal("0")
                diagnostics.append(ImportDiagnostic("warning", "MISSING_QUANTITY", "La partida se conserva con cantidad cero.", f"D{row}"))
            unit_price = _decimal_value(value_sheet.cell(row, 5).value, f"E{row}", diagnostics) or Decimal("0")
            line_total = _decimal_value(value_sheet.cell(row, 6).value, f"F{row}", diagnostics) or Decimal("0")
            calculated = (quantity * unit_price).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
            source_rounded = line_total.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
            if abs(calculated - source_rounded) > MONEY_QUANTUM:
                diagnostics.append(_difference_error(f"F{row}", _cents(source_rounded), _cents(calculated)))
            code_decimal = Decimal(str(item_number))
            code = str(int(code_decimal)) if code_decimal == code_decimal.to_integral_value() else str(item_number)
            item = ParsedBudgetItem(
                source_row=row,
                code=code,
                description=str(description or "Partida sin descripción").strip(),
                unit=str(value_sheet.cell(row, 3).value or "u").strip(),
                quantity=quantity.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP),
                unit_price=unit_price,
                line_total=line_total,
                line_total_cents=_cents(line_total),
                apu_source_row=_formula_reference(formula_sheet.cell(row, 5).value),
                total_cell=f"F{row}",
            )
            normalized_total_cents = item_total(_cents(unit_price), item.quantity)
            if normalized_total_cents != item.line_total_cents:
                diagnostics.append(ImportDiagnostic(
                    "warning",
                    "ITEM_PRICE_NORMALIZED",
                    f"El subtotal persistido se normalizará al precio en centavos; variación {normalized_total_cents - item.line_total_cents} centavos.",
                    item.total_cell,
                ))
            current["items"].append(item)  # type: ignore[union-attr]

        sections = tuple(
            ParsedBudgetSection(
                source_row=int(raw["source_row"]),
                classification=str(raw["classification"]),
                label=str(raw["label"]),
                total_cents=int(raw["total_cents"]),
                total_cell=str(raw["total_cell"]),
                items=tuple(raw["items"]),  # type: ignore[arg-type]
            )
            for raw in section_rows
        )
        if [section.classification for section in sections] != list(WORK_CLASSIFICATIONS):
            diagnostics.append(ImportDiagnostic("error", "SECTION_STRUCTURE", "Las nueve secciones no coinciden con el catálogo oficial.", "A8:F101"))
        if sum(len(section.items) for section in sections) != 85:
            diagnostics.append(ImportDiagnostic("error", "ITEM_COUNT", "Se esperaban 85 partidas.", "A8:F101"))
        for section in sections:
            calculated_total = sum(item.line_total_cents for item in section.items)
            if abs(calculated_total - section.total_cents) > 1:
                diagnostics.append(_difference_error(section.total_cell, section.total_cents, calculated_total))

        direct_value = _decimal_value(value_sheet["F103"].value, "F103", diagnostics) or Decimal("0")
        adjustment_value = _decimal_value(value_sheet["F104"].value, "F104", diagnostics) or Decimal("0")
        total_value = _decimal_value(value_sheet["F105"].value, "F105", diagnostics) or Decimal("0")
        direct_total_cents = _cents(direct_value)
        total_cents = _cents(total_value)
        section_sum = sum(section.total_cents for section in sections)
        if abs(section_sum - direct_total_cents) > 1:
            diagnostics.append(_difference_error("F103", direct_total_cents, section_sum))
        formula_104 = formula_sheet["F104"].value
        rate_match = re.search(r"\*\s*(\d+(?:\.\d+)?)", str(formula_104))
        if rate_match is None:
            diagnostics.append(ImportDiagnostic("error", "ADJUSTMENT_FORMULA", "No se pudo obtener la tasa de F104.", "F104"))
            rate = Decimal("0")
        else:
            rate = Decimal(rate_match.group(1)).quantize(RATE_QUANTUM)
        adjustment = ParsedAdjustment("IVA 15%", rate, _cents(adjustment_value), "F104")
        expected_adjustment = int((Decimal(direct_total_cents) * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if abs(expected_adjustment - adjustment.amount_cents) > 1:
            diagnostics.append(_difference_error("F104", adjustment.amount_cents, expected_adjustment))
        if abs(direct_total_cents + adjustment.amount_cents - total_cents) > 1:
            diagnostics.append(_difference_error("F105", total_cents, direct_total_cents + adjustment.amount_cents))
        referenced_rows = sorted({item.apu_source_row for section in sections for item in section.items if item.apu_source_row is not None})
        parsed_apus = tuple(
            parsed_apu
            for source_row in referenced_rows
            if (parsed_apu := _parse_apu_block(values["APUS"], source_row, diagnostics)) is not None
        )
        unavailable_apus: list[ParsedUnavailableApu] = []
        accepted_apus: list[ParsedApu] = []
        for parsed_apu in parsed_apus:
            unavailable = _unavailable_apu(parsed_apu, diagnostics)
            if unavailable is None:
                accepted_apus.append(parsed_apu)
            else:
                unavailable_apus.append(unavailable)
        apus = tuple(accepted_apus)
        parsed_apu_rows = {apu.source_row for apu in apus}
        for section in sections:
            for item in section.items:
                if item.apu_source_row is not None and item.apu_source_row not in parsed_apu_rows:
                    diagnostics.append(ImportDiagnostic(
                        "warning",
                        "APU_DETAIL_UNAVAILABLE",
                        f"La referencia APUS!F{item.apu_source_row} no contiene un bloque APU interpretable; se importará solo el precio.",
                        f"E{item.source_row}",
                    ))
        return ParsedReferenceBudget(
            path.name,
            source_date,
            sections,
            adjustment,
            apus,
            tuple(unavailable_apus),
            direct_total_cents,
            total_cents,
            tuple(diagnostics),
        )
    finally:
        formulas.close()
        values.close()


def _slug(value: str) -> str:
    normalized = _normalized_label(value).lower().replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", normalized) or "unit"


def _unit_for(session: Session, symbol: str, cache: dict[str, Unit]) -> Unit:
    key = symbol.casefold()
    if key in cache:
        return cache[key]
    for unit in session.scalars(select(Unit)).all():
        cache[unit.symbol.casefold()] = unit
    if key in cache:
        return cache[key]
    base_code = f"xls-{_slug(symbol)}"[:30]
    code = base_code
    suffix = 2
    existing_codes = set(session.scalars(select(Unit.code)).all())
    while code in existing_codes:
        code = f"{base_code[:26]}-{suffix}"
        suffix += 1
    unit = Unit(code=code, name=f"Unidad importada {symbol}", symbol=symbol, dimension="reference", display_precision=6)
    session.add(unit)
    session.flush()
    cache[key] = unit
    return unit


def _resource_code(name: str, category: str, unit_symbol: str) -> str:
    identity = "|".join((_normalized_label(name), category.casefold(), unit_symbol.casefold().strip()))
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12].upper()
    return f"XLS-R-{_slug(name)[:25]}-{digest}"[:50]


def _unavailable_details(apu: ParsedUnavailableApu) -> dict[str, object]:
    return {
        "source_row": apu.source_row,
        "source_name": apu.source_name,
        "source_direct_cost_cents": apu.source_direct_cost_cents,
        "component_subtotal_cents": apu.component_subtotal_cents,
        "component_variance_cents": apu.component_subtotal_cents - apu.source_direct_cost_cents,
        "source_indirect_rate": str(apu.indirect_rate),
        "source_other_indirect_cents": apu.other_indirect_cents,
        "source_complete_price_cents": apu.source_complete_price_cents,
        "expected_complete_price_cents": apu.expected_complete_price_cents,
        "complete_price_variance_cents": (
            apu.source_complete_price_cents - apu.expected_complete_price_cents
        ),
        "reasons": list(apu.reasons),
    }


def _apu_source_identity(item: ParsedBudgetItem, classification: str) -> tuple[str, str]:
    source_key = (
        f"APU-{item.apu_source_row}"
        if item.apu_source_row is not None
        else f"REF-{item.source_row}"
    )
    classification_prefix = WORK_CLASSIFICATIONS[classification][1]
    return f"{source_key}|CLASS-{classification}", f"XLS-{source_key}-{classification_prefix}"


def _published_price_apu(
    session: Session,
    item: ParsedBudgetItem,
    classification: str,
    unit: Unit,
    source_date: date,
    apu_details: dict[int, ParsedApu],
    unavailable_apu_details: dict[int, ParsedUnavailableApu],
    unit_cache: dict[str, Unit],
) -> ApuVersion:
    source_key, apu_code = _apu_source_identity(item, classification)
    existing = session.scalar(select(Apu).where(Apu.code == apu_code))
    if existing is not None:
        if existing.classification != classification:
            raise ReferenceImportError(
                f"El APU importado {apu_code} no coincide con la clasificación {classification}."
            )
        if existing.work_classification_id is None:
            existing.work_classification_id = work_classification(session, classification).id
        version = next((candidate for candidate in existing.versions if candidate.status == "published"), None)
        if version is not None:
            return version

    detail = apu_details.get(item.apu_source_row or -1)
    if detail is not None and existing is None:
        description = f"APU detallado importado desde APUS!F{detail.source_row}."
        existing = Apu(
            code=apu_code,
            display_number=next_number(session, "apu:general"),
            name=(detail.name or item.description)[:255],
            description=description,
            output_unit_id=unit.id,
            scope="general",
            project_id=None,
            source_apu_id=None,
            classification=classification,
            work_classification_id=work_classification(session, classification).id,
            status="published",
        )
        version = ApuVersion(
            apu=existing,
            version_number=1,
            status="published",
            base_date=source_date,
            direct_cost_cents=detail.direct_cost_cents,
            indirect_rate=detail.indirect_rate,
            other_indirect_cents=detail.other_indirect_cents,
            unit_price_cents=detail.unit_price_cents,
            notes=description,
            change_reason="Importación detallada del Excel de referencia",
            published_at=datetime.now(UTC),
            row_version=2,
        )
        session.add_all([existing, version])
        session.flush()
        for sort_order, parsed_component in enumerate(detail.components, start=1):
            component_unit = _unit_for(session, parsed_component.unit, unit_cache)
            resource_code = _resource_code(parsed_component.name, parsed_component.category, parsed_component.unit)
            resource = session.scalar(select(Resource).where(Resource.code == resource_code))
            if resource is None:
                resource = Resource(
                    code=resource_code,
                    display_number=next_number(session, "resource"),
                    name=parsed_component.name[:255],
                    category=parsed_component.category,
                    unit_id=component_unit.id,
                    description=f"Componente importado desde APUS!A{parsed_component.source_row}.",
                )
                session.add(resource)
                session.flush()
            amount_cents = _cents(parsed_component.unit_price)
            price = session.scalar(select(ResourcePrice).where(
                ResourcePrice.resource_id == resource.id,
                ResourcePrice.amount_cents == amount_cents,
                ResourcePrice.source == REFERENCE_SYSTEM,
                ResourcePrice.captured_at == source_date,
                ResourcePrice.valid_from == source_date,
            ))
            if price is None:
                price = ResourcePrice(
                    resource_id=resource.id,
                    amount_cents=amount_cents,
                    source=REFERENCE_SYSTEM,
                    supplier=None,
                    canton_id=location_repository.cuenca(session).id,
                    captured_at=source_date,
                    valid_from=source_date,
                    valid_to=None,
                    tax_included=False,
                    tax_rate=None,
                    notes=f"Tarifa desde APUS!{parsed_component.source_row}.",
                )
                session.add(price)
                session.flush()
            component = ApuComponent(
                version=version,
                resource_id=resource.id,
                resource_price_id=price.id,
                input_quantity=parsed_component.quantity,
                consumption_coefficient=parsed_component.effective_coefficient,
                waste_rate=Decimal("0.000000"),
                performance=parsed_component.performance,
                sort_order=sort_order,
                unit_price_cents=price.amount_cents,
                subtotal_cents=parsed_component.subtotal_cents,
            )
            session.add(component)
            session.flush()
            quantity_column = "B" if parsed_component.category in {"equipment", "labor"} else "D"
            price_column = "C" if parsed_component.category in {"equipment", "labor"} else "E"
            session.add(ExternalReference(
                entity_type="resource_component",
                entity_id=component.id,
                system=REFERENCE_SYSTEM,
                system_version=source_date.isoformat(),
                external_id=f"{source_key}-COMPONENT-{parsed_component.source_row}",
                scope_id=None,
                uri=f"APUS!F{parsed_component.source_row}",
                details={
                    "apu_source_row": detail.source_row,
                    "component_source_row": parsed_component.source_row,
                    "quantity_cell": f"APUS!{quantity_column}{parsed_component.source_row}",
                    "unit_price_cell": f"APUS!{price_column}{parsed_component.source_row}",
                    "subtotal_cell": f"APUS!F{parsed_component.source_row}",
                    "effective_coefficient": str(parsed_component.effective_coefficient),
                    "subtotal_cents": parsed_component.subtotal_cents,
                },
            ))
        session.flush()
        session.add(ExternalReference(
            entity_type="apu",
            entity_id=existing.id,
            system=REFERENCE_SYSTEM,
            system_version=source_date.isoformat(),
            external_id=source_key,
            scope_id=None,
            uri=f"APUS!F{detail.source_row}",
            details={"source_row": detail.source_row, "price_only": False, "component_count": len(detail.components)},
        ))
        return version

    amount_cents = _cents(item.unit_price)
    resource_code = f"XLS-AUX-{source_key}"[:50]
    resource = session.scalar(select(Resource).where(Resource.code == resource_code))
    if resource is None:
        resource = Resource(
            code=resource_code,
            display_number=next_number(session, "resource"),
            name=f"Precio ofertado: {item.description}"[:255],
            category="auxiliary",
            unit_id=unit.id,
            description="Recurso auxiliar congelado desde el Excel de referencia.",
        )
        session.add(resource)
        session.flush()
    price = session.scalar(select(ResourcePrice).where(ResourcePrice.resource_id == resource.id, ResourcePrice.source == REFERENCE_SYSTEM))
    if price is None:
        price = ResourcePrice(
            resource_id=resource.id,
            amount_cents=amount_cents,
            source=REFERENCE_SYSTEM,
            supplier=None,
            canton_id=location_repository.cuenca(session).id,
            captured_at=source_date,
            valid_from=source_date,
            valid_to=None,
            tax_included=False,
            tax_rate=None,
            notes=f"{item.total_cell}; precio unitario desde E{item.source_row}.",
        )
        session.add(price)
        session.flush()
    if existing is None:
        has_apu_reference = item.apu_source_row is not None
        description = (
            f"Referencia importada desde APUS!F{item.apu_source_row}; precio fuente consolidado."
            if has_apu_reference
            else "APU auxiliar solo-precio: el presupuesto fuente no contiene una descomposición APU."
        )
        existing = Apu(
            code=apu_code,
            display_number=next_number(session, "apu:general"),
            name=item.description[:255],
            description=description,
            output_unit_id=unit.id,
            scope="general",
            project_id=None,
            source_apu_id=None,
            classification=classification,
            work_classification_id=work_classification(session, classification).id,
            status="published",
        )
        version = ApuVersion(
            apu=existing,
            version_number=1,
            status="published",
            base_date=source_date,
            direct_cost_cents=amount_cents,
            indirect_rate=Decimal("0.000000"),
            other_indirect_cents=0,
            unit_price_cents=amount_cents,
            notes=description,
            change_reason="Importación del Excel de referencia",
            published_at=datetime.now(UTC),
            row_version=2,
        )
        component = ApuComponent(
            version=version,
            resource_id=resource.id,
            resource_price_id=price.id,
            input_quantity=Decimal("1.000000"),
            consumption_coefficient=Decimal("1.000000"),
            waste_rate=Decimal("0.000000"),
            performance=None,
            sort_order=1,
            unit_price_cents=amount_cents,
            subtotal_cents=amount_cents,
        )
        session.add_all([existing, version, component])
        session.flush()
        external_details: dict[str, object] = {
            "source_row": item.apu_source_row or item.source_row,
            "price_only": True,
        }
        unavailable = unavailable_apu_details.get(item.apu_source_row or -1)
        if unavailable is not None:
            external_details["detailed_apu_unavailable"] = _unavailable_details(unavailable)
        session.add(ExternalReference(
            entity_type="apu",
            entity_id=existing.id,
            system=REFERENCE_SYSTEM,
            system_version=source_date.isoformat(),
            external_id=source_key,
            scope_id=None,
            uri=f"APUS!F{item.apu_source_row}" if item.apu_source_row else item.total_cell,
            details=external_details,
        ))
        return version
    raise ReferenceImportError(f"El APU {apu_code} existe sin versión publicada.")


def _repair_existing_budget_links(
    session: Session,
    budget: Budget,
    parsed: ParsedReferenceBudget,
    import_key: str,
    correlation_id: UUID,
) -> Budget:
    parsed_items = {
        item.source_row: (section.classification, item)
        for section in parsed.sections
        for item in section.items
    }
    references = session.scalars(
        select(ExternalReference).where(
            ExternalReference.entity_type == "budget_item",
            ExternalReference.system == REFERENCE_SYSTEM,
            ExternalReference.scope_id == str(budget.project_id),
        )
    ).all()
    references_by_external_id = {reference.external_id: reference for reference in references}
    apu_details = {apu.source_row: apu for apu in parsed.apus}
    unavailable_apu_details = {apu.source_row: apu for apu in parsed.unavailable_apus}
    unit_cache: dict[str, Unit] = {}
    repaired = False

    for source_row, (parsed_classification, parsed_item) in parsed_items.items():
        item_reference = references_by_external_id.get(f"{import_key}|ITEM-{source_row}")
        if item_reference is None:
            continue
        budget_item = session.get(BudgetItem, item_reference.entity_id)
        if budget_item is None:
            continue
        section = session.get(BudgetSection, budget_item.section_id)
        current_version = session.get(ApuVersion, budget_item.apu_version_id)
        if section is None or current_version is None:
            continue
        classification = section.classification or parsed_classification
        if current_version.apu.classification == classification:
            continue
        unit = session.get(Unit, budget_item.unit_id)
        if unit is None:
            raise ReferenceImportError(
                f"La partida importada {budget_item.code} no tiene una unidad válida."
            )
        target_version = _published_price_apu(
            session,
            parsed_item,
            classification,
            unit,
            parsed.source_date,
            apu_details,
            unavailable_apu_details,
            unit_cache,
        )
        if target_version.unit_price_cents != budget_item.unit_price_cents:
            raise ReferenceImportError(
                f"La reparación de {budget_item.code} cambiaría su precio unitario congelado."
            )
        before = {
            "apu_version_id": str(current_version.id),
            "apu_classification": current_version.apu.classification,
        }
        after = {
            "apu_version_id": str(target_version.id),
            "apu_classification": target_version.apu.classification,
        }
        budget_item.apu_version_id = target_version.id
        details = dict(item_reference.details or {})
        link_repairs = list(details.get("link_repairs", []))
        link_repairs.append({
            "before_apu_version_id": str(current_version.id),
            "before_apu_classification": current_version.apu.classification,
            "after_apu_version_id": str(target_version.id),
            "after_apu_classification": target_version.apu.classification,
        })
        details["link_repairs"] = link_repairs
        item_reference.details = details
        write_audit_event(
            session,
            entity_type="budget_item",
            entity_id=budget_item.id,
            action="repair",
            before=before,
            after=after,
            correlation_id=correlation_id,
            reason="Reparación idempotente de clasificación APU importada",
        )
        repaired = True

    if repaired:
        session.commit()
        session.expire_all()
        refreshed = budget_repository.get_budget(session, budget.id)
        if refreshed is None:
            raise ReferenceImportError("No se pudo recuperar el presupuesto reparado.")
        return refreshed
    return budget


def import_reference_budget(
    session: Session,
    workbook_path: str | Path,
    project_id: UUID,
    correlation_id: UUID,
) -> Budget:
    parsed = parse_reference_budget(workbook_path)
    errors = tuple(diagnostic for diagnostic in parsed.diagnostics if diagnostic.level == "error")
    if errors:
        raise ReferenceImportError("El libro de referencia no superó la reconciliación.", errors)
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise ReferenceImportError("El proyecto destino no existe o está archivado.")
    import_key = f"{parsed.source_name}|{parsed.source_date.isoformat()}|{project_id}"
    reference = session.scalar(select(ExternalReference).where(
        ExternalReference.entity_type == "budget",
        ExternalReference.system == REFERENCE_SYSTEM,
        ExternalReference.external_id == import_key,
    ))
    if reference is not None:
        existing_budget = budget_repository.get_budget(session, reference.entity_id)
        if existing_budget is not None:
            return _repair_existing_budget_links(
                session,
                existing_budget,
                parsed,
                import_key,
                correlation_id,
            )

    digest = hashlib.sha256(import_key.encode("utf-8")).hexdigest()[:10].upper()
    budget = Budget(
        project_id=project_id,
        display_number=next_number(session, f"budget:{project_id}"),
        code=f"XLS-{digest}",
        name=f"Presupuesto de referencia {parsed.source_date.isoformat()}",
        revision_number=1,
        previous_budget_id=None,
        base_date=parsed.source_date,
        status="published",
        direct_total_cents=0,
        adjustment_total_cents=0,
        total_cents=0,
        published_at=datetime.now(UTC),
        row_version=2,
    )
    session.add(budget)
    session.flush()
    unit_cache: dict[str, Unit] = {}
    apu_details = {apu.source_row: apu for apu in parsed.apus}
    unavailable_apu_details = {apu.source_row: apu for apu in parsed.unavailable_apus}
    normalized_direct_cents = 0
    for section_index, parsed_section in enumerate(parsed.sections, start=1):
        label, prefix = WORK_CLASSIFICATIONS[parsed_section.classification]
        section = BudgetSection(
            budget_id=budget.id,
            parent_id=None,
            code=prefix,
            name=label,
            classification=parsed_section.classification,
            work_classification_id=work_classification(
                session, parsed_section.classification
            ).id,
            sort_order=section_index,
        )
        session.add(section)
        session.flush()
        used_item_codes: set[str] = set()
        for item_index, parsed_item in enumerate(parsed_section.items, start=1):
            unit = _unit_for(session, parsed_item.unit, unit_cache)
            version = _published_price_apu(
                session,
                parsed_item,
                parsed_section.classification,
                unit,
                parsed.source_date,
                apu_details,
                unavailable_apu_details,
                unit_cache,
            )
            item_code = parsed_item.code
            if item_code in used_item_codes:
                item_code = f"{item_code}-R{parsed_item.source_row}"
            used_item_codes.add(item_code)
            normalized_line_total_cents = item_total(version.unit_price_cents, parsed_item.quantity)
            normalized_direct_cents += normalized_line_total_cents
            budget_item = BudgetItem(
                section_id=section.id,
                code=item_code,
                description=parsed_item.description,
                quantity=parsed_item.quantity,
                unit_id=unit.id,
                apu_version_id=version.id,
                unit_price_cents=version.unit_price_cents,
                subtotal_cents=normalized_line_total_cents,
                sort_order=item_index,
            )
            session.add(budget_item)
            session.flush()
            item_reference_details: dict[str, object] = {
                "source_row": parsed_item.source_row,
                "source_unit_price": str(parsed_item.unit_price),
                "source_unit_price_cell": f"E{parsed_item.source_row}",
                "source_line_total_cents": parsed_item.line_total_cents,
                "source_line_total_cell": parsed_item.total_cell,
                "normalized_unit_price_cents": version.unit_price_cents,
                "normalized_line_total_cents": normalized_line_total_cents,
                "variance_cents": normalized_line_total_cents - parsed_item.line_total_cents,
                "price_only": parsed_item.apu_source_row is None or parsed_item.apu_source_row not in apu_details,
            }
            unavailable = unavailable_apu_details.get(parsed_item.apu_source_row or -1)
            if unavailable is not None:
                item_reference_details["detailed_apu_unavailable"] = _unavailable_details(unavailable)
            session.add(ExternalReference(
                entity_type="budget_item",
                entity_id=budget_item.id,
                system=REFERENCE_SYSTEM,
                system_version=parsed.source_date.isoformat(),
                external_id=f"{import_key}|ITEM-{parsed_item.source_row}",
                scope_id=str(project_id),
                uri=parsed_item.total_cell,
                details=item_reference_details,
            ))
    normalized_adjustment_cents = percentage_total(normalized_direct_cents, parsed.adjustment.rate)
    normalized_total_cents = normalized_direct_cents + normalized_adjustment_cents
    require_safe_cents(total_presupuesto=normalized_total_cents)
    budget.direct_total_cents = normalized_direct_cents
    budget.adjustment_total_cents = normalized_adjustment_cents
    budget.total_cents = normalized_total_cents
    adjustment = BudgetAdjustment(
        budget_id=budget.id,
        name=parsed.adjustment.label,
        cost_type="indirect",
        kind="percentage",
        sort_order=1,
        rate=parsed.adjustment.rate,
        fixed_cents=None,
        base="direct",
        amount_cents=normalized_adjustment_cents,
    )
    session.add(adjustment)
    session.flush()
    session.add(ExternalReference(
        entity_type="budget",
        entity_id=budget.id,
        system=REFERENCE_SYSTEM,
        system_version=parsed.source_date.isoformat(),
        external_id=import_key,
        scope_id=str(project_id),
        uri=str(Path(workbook_path).resolve()),
        details={
            "diagnostics": [asdict(value) for value in parsed.diagnostics],
            "sections": 9,
            "items": 85,
            "source_totals_cents": {
                "direct": parsed.direct_total_cents,
                "adjustment": parsed.adjustment.amount_cents,
                "total": parsed.total_cents,
            },
            "normalized_totals_cents": {
                "direct": normalized_direct_cents,
                "adjustment": normalized_adjustment_cents,
                "total": normalized_total_cents,
            },
            "variance_cents": {
                "direct": normalized_direct_cents - parsed.direct_total_cents,
                "adjustment": normalized_adjustment_cents - parsed.adjustment.amount_cents,
                "total": normalized_total_cents - parsed.total_cents,
            },
        },
    ))
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="import",
        before=None,
        after={"status": budget.status, "direct_total_cents": budget.direct_total_cents, "adjustment_total_cents": budget.adjustment_total_cents, "total_cents": budget.total_cents},
        correlation_id=correlation_id,
        reason=f"Importado desde {parsed.source_name}",
    )
    session.commit()
    imported = budget_repository.get_budget(session, budget.id)
    if imported is None:
        raise ReferenceImportError("No se pudo recuperar el presupuesto importado.")
    return imported


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa el presupuesto Excel de referencia de forma idempotente.")
    parser.add_argument("workbook", type=Path)
    parser.add_argument("project_id", type=UUID)
    arguments = parser.parse_args()
    with SessionLocal() as session:
        budget = import_reference_budget(session, arguments.workbook, arguments.project_id, uuid4())
        print(json.dumps({"budget_id": str(budget.id), "total_cents": budget.total_cents}, ensure_ascii=False))


if __name__ == "__main__":
    main()
