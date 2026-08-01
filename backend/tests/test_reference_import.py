import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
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


@pytest.fixture
def reference_workbook() -> Path:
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


def test_reference_budget_parser_finds_and_reconciles_official_structure(reference_workbook):
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    parsed = parse_reference_budget(reference_workbook)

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
    detailed = next(apu for apu in parsed.apus if apu.source_row == 28)
    assert len(detailed.components) > 1
    assert {component.category for apu in parsed.apus for component in apu.components} == {
        "equipment", "labor", "material",
    }


def test_reference_import_is_idempotent_and_links_every_item(session, reference_workbook, reference_project):
    parsed = parse_reference_budget(reference_workbook)
    first = import_reference_budget(session, reference_workbook, reference_project.id, uuid4())
    second = import_reference_budget(session, reference_workbook, reference_project.id, uuid4())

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
