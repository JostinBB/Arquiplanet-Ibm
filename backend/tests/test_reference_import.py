import json
import os
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.apus.models import Apu, ApuComponent, ApuVersion
from app.resources.models import Resource
from app.budgets.models import BudgetItem
from app.core.catalogs import WORK_CLASSIFICATIONS
from app.core.models import ExternalReference
from app.costs.calculator import item_total, percentage_total
from app.imports.reference_budget import import_reference_budget, parse_reference_budget
from app.projects import service as project_service
from app.projects.schemas import ProjectCreate


DEFAULT_REFERENCE_WORKBOOK = Path(r"C:\Users\josti\Downloads\PRESUPUESTO (1) - completo (1).xlsx")
EXPECTED_PATH = Path(__file__).parent / "fixtures" / "reference_budget_expected.json"
SECTION_ROWS = (8, 10, 19, 28, 40, 48, 59, 84, 97)


def _cache_formulas(path: Path, formulas: dict[str, dict[str, tuple[str, Decimal]]]) -> None:
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", namespace)
    rewritten = path.with_name(f"{path.stem}-cached.xlsx")
    with ZipFile(path, "r") as source, ZipFile(rewritten, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename in formulas:
                root = ET.fromstring(payload)
                cells = {cell.attrib["r"]: cell for cell in root.iter(f"{{{namespace}}}c")}
                for coordinate, (formula, cached_value) in formulas[info.filename].items():
                    cell = cells[coordinate]
                    cell.attrib.pop("t", None)
                    for child in list(cell):
                        cell.remove(child)
                    ET.SubElement(cell, f"{{{namespace}}}f").text = formula
                    ET.SubElement(cell, f"{{{namespace}}}v").text = str(cached_value)
                payload = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            target.writestr(info, payload)
    rewritten.replace(path)


def _synthetic_reference_workbook(
    path: Path,
    *,
    apu_name: str = "Detailed synthetic APU",
    direct_cost: Decimal = Decimal("1.00"),
    component_subtotal: Decimal = Decimal("1.00"),
    offered_price: Decimal = Decimal("1.00"),
) -> Path:
    workbook = Workbook()
    budget = workbook.active
    budget.title = "PRESUPUESTO"
    apus = workbook.create_sheet("APUS")
    workbook.properties.modified = workbook.properties.created = datetime(2026, 7, 2)
    item_number = 1
    section_item_counts: dict[int, int] = {}
    for index, section_row in enumerate(SECTION_ROWS):
        next_section = SECTION_ROWS[index + 1] if index + 1 < len(SECTION_ROWS) else 102
        section_item_counts[section_row] = next_section - section_row - 1
    classifications = list(WORK_CLASSIFICATIONS.items())
    for row in range(8, 102):
        if row in SECTION_ROWS:
            classification_index = SECTION_ROWS.index(row)
            budget.cell(row, 2, classifications[classification_index][1][0])
            budget.cell(row, 6, Decimal(section_item_counts[row]))
            continue
        budget.cell(row, 1, item_number)
        budget.cell(row, 2, "Detailed budget item" if row == 9 else "Price-only budget item")
        budget.cell(row, 3, "u")
        budget.cell(row, 4, Decimal("1.000000"))
        budget.cell(row, 5, Decimal("1.00"))
        budget.cell(row, 6, Decimal("1.00"))
        item_number += 1
    budget["F103"] = Decimal("85.00")
    budget["F104"] = Decimal("12.75")
    budget["F105"] = Decimal("97.75")

    apus["A1"] = "ANÁLISIS DE PRECIOS UNITARIOS"
    apus["A2"] = apu_name
    apus["E2"] = "UNIDAD:"
    apus["F2"] = "u"
    apus["A3"] = "MATERIALES"
    apus["A4"] = "DESCRIPCIÓN"
    apus["A5"] = "Synthetic material"
    apus["C5"] = "u"
    apus["D5"] = Decimal("1.000000")
    apus["E5"] = component_subtotal
    apus["F5"] = component_subtotal
    apus["C6"] = "TOTAL COSTO DIRECTO"
    apus["F6"] = direct_cost
    apus["C7"] = "INDIRECTOS Y UTILIDADES"
    apus["E7"] = Decimal("0.000000")
    apus["C8"] = "OTROS INDIRECTOS"
    apus["F8"] = Decimal("0.00")
    apus["C10"] = "VALOR OFERTADO"
    apus["F10"] = offered_price
    workbook.save(path)

    budget_formulas = {
        "E9": ("APUS!F10", Decimal("1.00")),
        "F103": ("SUM(F8:F101)", Decimal("85.00")),
        "F104": ("F103*0.15", Decimal("12.75")),
        "F105": ("F103+F104", Decimal("97.75")),
    }
    for section_row, count in section_item_counts.items():
        budget_formulas[f"F{section_row}"] = (
            f"SUM(F{section_row + 1}:F{section_row + count})",
            Decimal(count),
        )
    _cache_formulas(path, {"xl/worksheets/sheet1.xml": budget_formulas})
    return path


@pytest.fixture
def reference_workbook(tmp_path) -> Path:
    return _synthetic_reference_workbook(tmp_path / "portable-reference.xlsx")


@pytest.fixture
def real_reference_workbook() -> Path:
    path = Path(os.getenv("REFERENCE_BUDGET_XLSX", DEFAULT_REFERENCE_WORKBOOK))
    if not path.is_file():
        pytest.skip(f"Libro de referencia no disponible: {path}")
    return path


@pytest.fixture
def reference_project(session):
    return project_service.create_project(
        session,
        ProjectCreate(code="XLS-PRJ", name="Importación de referencia", base_date=date(2026, 7, 2)),
        uuid4(),
    )


def test_portable_reference_parser_and_import_are_reproducible(
    session, reference_workbook, reference_project,
):
    formulas = load_workbook(reference_workbook, data_only=False)
    values = load_workbook(reference_workbook, data_only=True)
    assert formulas["PRESUPUESTO"]["E9"].value == "=APUS!F10"
    assert values["PRESUPUESTO"]["E9"].value == 1
    formulas.close()
    values.close()
    parsed = parse_reference_budget(reference_workbook)
    assert [section.classification for section in parsed.sections] == list(WORK_CLASSIFICATIONS)
    assert sum(len(section.items) for section in parsed.sections) == 85
    assert len(parsed.apus) == 1
    assert not [diagnostic for diagnostic in parsed.diagnostics if diagnostic.level == "error"]

    first = import_reference_budget(session, reference_workbook, reference_project.id, uuid4())
    counts = {
        "apus": session.scalar(select(func.count()).select_from(Apu)),
        "items": session.scalar(select(func.count()).select_from(BudgetItem)),
        "components": session.scalar(select(func.count()).select_from(ApuComponent)),
    }
    second = import_reference_budget(session, reference_workbook, reference_project.id, uuid4())
    assert first.id == second.id
    assert len(first.sections) == 9
    assert sum(len(section.items) for section in first.sections) == 85
    assert first.total_cents == 9_775
    assert counts == {
        "apus": session.scalar(select(func.count()).select_from(Apu)),
        "items": session.scalar(select(func.count()).select_from(BudgetItem)),
        "components": session.scalar(select(func.count()).select_from(ApuComponent)),
    }
    assert session.scalar(select(Apu).where(Apu.code == "XLS-APU-10")) is not None
    assert session.scalar(select(Apu).where(Apu.code == "XLS-REF-11")) is not None


@pytest.mark.parametrize(
    ("case", "overrides", "diagnostic_code"),
    [
        ("formula-error", {"apu_name": "#REF!"}, "APU_TEXT_IDENTITY_INVALID"),
        (
            "component-mismatch",
            {"direct_cost": Decimal("1.00"), "component_subtotal": Decimal("1.03")},
            "APU_COMPONENT_TOTAL_MISMATCH",
        ),
        (
            "complete-price-mismatch",
            {"offered_price": Decimal("1.03")},
            "APU_COMPLETE_PRICE_MISMATCH",
        ),
    ],
)
def test_unreconciled_apu_detail_falls_back_to_budget_identity_and_price(
    session, tmp_path, reference_project, case, overrides, diagnostic_code,
):
    workbook_path = _synthetic_reference_workbook(tmp_path / f"{case}.xlsx", **overrides)

    parsed = parse_reference_budget(workbook_path)

    assert parsed.apus == ()
    assert len(parsed.unavailable_apus) == 1
    unavailable = parsed.unavailable_apus[0]
    assert unavailable.source_row == 10
    assert diagnostic_code in unavailable.reasons
    assert any(
        diagnostic.level == "warning" and diagnostic.code == diagnostic_code
        for diagnostic in parsed.diagnostics
    )
    imported = import_reference_budget(session, workbook_path, reference_project.id, uuid4())
    fallback = session.scalar(select(Apu).where(Apu.code == "XLS-APU-10"))
    assert fallback.name == "Detailed budget item"
    assert fallback.versions[0].direct_cost_cents == 100
    assert fallback.versions[0].unit_price_cents == 100
    reference = session.scalar(select(ExternalReference).where(
        ExternalReference.entity_type == "apu",
        ExternalReference.entity_id == fallback.id,
    ))
    assert reference.details["detailed_apu_unavailable"]["source_row"] == 10
    assert diagnostic_code in reference.details["detailed_apu_unavailable"]["reasons"]
    assert "component_variance_cents" in reference.details["detailed_apu_unavailable"]
    assert "complete_price_variance_cents" in reference.details["detailed_apu_unavailable"]
    assert imported.total_cents == 9_775


def test_real_reference_budget_parser_finds_and_reconciles_official_structure(real_reference_workbook):
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    parsed = parse_reference_budget(real_reference_workbook)

    assert [section.classification for section in parsed.sections] == list(WORK_CLASSIFICATIONS)
    assert sum(len(section.items) for section in parsed.sections) == 85
    assert parsed.adjustment.rate == Decimal("0.150000")
    assert parsed.direct_total_cents == expected["direct_total_cents"]
    assert parsed.adjustment.amount_cents == expected["adjustment_cents"]
    assert parsed.total_cents == expected["total_cents"]
    assert {item.total_cell: item.line_total_cents for section in parsed.sections for item in section.items} == expected["items"]
    assert {section.total_cell: section.total_cents for section in parsed.sections} == expected["sections"]
    assert any(diagnostic.code == "MISSING_QUANTITY" and diagnostic.cell == "D33" for diagnostic in parsed.diagnostics)
    assert any(diagnostic.code == "ITEM_PRICE_NORMALIZED" and diagnostic.cell == "F41" for diagnostic in parsed.diagnostics)
    assert any(diagnostic.code == "APU_DETAIL_UNAVAILABLE" and diagnostic.cell == "E34" for diagnostic in parsed.diagnostics)
    assert not [diagnostic for diagnostic in parsed.diagnostics if diagnostic.level == "error"]
    assert len(parsed.apus) == 35
    assert len(parsed.unavailable_apus) == 8
    assert {119, 148, 447, 606, 639, 1057, 1090, 1259} == {
        unavailable.source_row for unavailable in parsed.unavailable_apus
    }
    detailed = next(apu for apu in parsed.apus if apu.source_row == 28)
    assert len(detailed.components) > 1
    assert {component.category for apu in parsed.apus for component in apu.components} == {
        "equipment", "labor", "material",
    }


def test_real_reference_import_is_idempotent_and_links_every_item(session, real_reference_workbook, reference_project):
    parsed = parse_reference_budget(real_reference_workbook)
    first = import_reference_budget(session, real_reference_workbook, reference_project.id, uuid4())
    second = import_reference_budget(session, real_reference_workbook, reference_project.id, uuid4())

    assert first.id == second.id
    assert len(first.sections) == 9
    assert sum(len(section.items) for section in first.sections) == 85
    assert all(item.apu_version_id for section in first.sections for item in section.items)
    imported_items = [item for section in first.sections for item in section.items]
    assert all(item.subtotal_cents == item_total(item.unit_price_cents, item.quantity) for item in imported_items)
    normalized_direct = sum(item.subtotal_cents for item in imported_items)
    normalized_adjustment = percentage_total(normalized_direct, Decimal("0.150000"))
    assert first.direct_total_cents == normalized_direct == 9_121_774
    assert first.adjustment_total_cents == normalized_adjustment == 1_368_266
    assert first.total_cents == normalized_direct + normalized_adjustment == 10_490_040
    assert first.adjustments[0].rate == Decimal("0.150000")
    assert session.scalar(select(func.count()).select_from(BudgetItem).where(BudgetItem.quantity == 0)) == 1
    linked_statuses = session.scalars(
        select(ApuVersion.status).join(BudgetItem, BudgetItem.apu_version_id == ApuVersion.id)
    ).all()
    assert linked_statuses and set(linked_statuses) == {"published"}
    imported_apu = session.scalar(select(Apu).where(Apu.code == "XLS-APU-28"))
    assert imported_apu is not None
    assert session.scalar(select(func.count()).select_from(ApuComponent).where(ApuComponent.apu_version_id == imported_apu.versions[0].id)) > 1
    detailed_categories = set(session.scalars(
        select(Resource.category).join(ApuComponent, ApuComponent.resource_id == Resource.id).where(
            ApuComponent.apu_version_id == imported_apu.versions[0].id
        )
    ))
    assert {"equipment", "labor", "material"} <= detailed_categories
    detailed_resources = session.scalars(select(Resource).where(Resource.code.like("XLS-R-%"))).all()
    expected_resource_keys = {
        (component.name.casefold().strip(), component.category, component.unit.casefold().strip())
        for apu in parsed.apus
        for component in apu.components
    }
    assert len(detailed_resources) == len(expected_resource_keys)
    assert sum(len(apu.components) for apu in parsed.apus) > len(detailed_resources)
    component_references = session.scalars(
        select(ExternalReference).where(
            ExternalReference.entity_type == "resource_component",
            ExternalReference.system == "arquiplanet.reference_excel",
        )
    ).all()
    assert len(component_references) == sum(len(apu.components) for apu in parsed.apus)
    assert all(reference.details["subtotal_cell"].startswith("APUS!F") for reference in component_references)
    item_references = session.scalars(
        select(ExternalReference).where(
            ExternalReference.entity_type == "budget_item",
            ExternalReference.system == "arquiplanet.reference_excel",
        )
    ).all()
    assert len(item_references) == 85
    row_41_reference = next(reference for reference in item_references if reference.details["source_row"] == 41)
    assert row_41_reference.details == {
        "source_row": 41,
        "source_unit_price": "2.9481859999999998",
        "source_unit_price_cell": "E41",
        "source_line_total_cents": 1_552_190,
        "source_line_total_cell": "F41",
        "normalized_unit_price_cents": 295,
        "normalized_line_total_cents": 1_553_146,
        "variance_cents": 956,
        "price_only": False,
    }
    missing_detail_reference = next(reference for reference in item_references if reference.details["source_row"] == 34)
    assert missing_detail_reference.details["price_only"] is True
    rejected_detail_reference = next(reference for reference in item_references if reference.details["source_row"] == 26)
    assert rejected_detail_reference.details["price_only"] is True
    assert "APU_TEXT_IDENTITY_INVALID" in rejected_detail_reference.details[
        "detailed_apu_unavailable"
    ]["reasons"]
    budget_reference = session.scalar(select(ExternalReference).where(ExternalReference.entity_type == "budget"))
    assert budget_reference.details["source_totals_cents"] == {
        "direct": 9_120_116,
        "adjustment": 1_368_017,
        "total": 10_488_133,
    }
    assert budget_reference.details["normalized_totals_cents"] == {
        "direct": 9_121_774,
        "adjustment": 1_368_266,
        "total": 10_490_040,
    }
    assert budget_reference.details["variance_cents"] == {
        "direct": 1_658,
        "adjustment": 249,
        "total": 1_907,
    }
