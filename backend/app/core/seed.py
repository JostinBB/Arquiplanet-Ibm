import os
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.apus import service as apu_service
from app.apus.models import Apu, ApuVersion
from app.apus.schemas import ApuComponentCreate, ApuCreate, PublishRequest
from app.budgets import service as budget_service
from app.budgets.models import Budget, BudgetAdjustment, BudgetItem, BudgetSection
from app.budgets.schemas import AdjustmentCreate, BudgetCreate, ItemCreate, SectionCreate
from app.core.database import SessionLocal
from app.projects import service as project_service
from app.projects.models import Project, Unit
from app.projects.schemas import ProjectCreate, UnitCreate
from app.resources import service as resource_service
from app.resources.models import Resource, ResourcePrice
from app.resources.schemas import ResourceCreate, ResourcePriceCreate
from app.locations.seed import seed_catalogs
from app.locations import repository as location_repository
from app.templates import service as template_service
from app.documents.seed import seed_document_categories


DEMO_PROJECT_CODE = "PRJ-001"


def seed_demo(session: Session) -> dict[str, str]:
    """Create or resume the demo dataset after any partially completed startup."""
    correlation_id = uuid4()
    seed_catalogs(session)
    seed_document_categories(session)
    template_service.seed_project_templates(session)
    cuenca = location_repository.cuenca(session)
    sayausi = location_repository.sayausi(session)

    sack = session.scalar(select(Unit).where(Unit.code == "saco"))
    if sack is None:
        sack = project_service.create_unit(
            session,
            UnitCreate(code="saco", name="Saco de 50 kg", symbol="saco", dimension="mass", display_precision=3),
            correlation_id,
        )
    cubic_meter = session.scalar(select(Unit).where(Unit.code == "m3"))
    if cubic_meter is None:
        cubic_meter = project_service.create_unit(
            session,
            UnitCreate(code="m3", name="Metro cúbico", symbol="m³", dimension="volume", display_precision=3),
            correlation_id,
        )

    project = session.scalar(select(Project).where(Project.code == DEMO_PROJECT_CODE))
    if project is None:
        project = project_service.create_project(
            session,
            ProjectCreate(
                code=DEMO_PROJECT_CODE,
                name="Casa Bellavista",
                description="Vivienda unifamiliar de demostración",
                canton_id=cuenca.id,
                parish_id=sayausi.id if sayausi else None,
                currency="USD",
                base_date=date(2026, 7, 31),
                default_indirect_rate=Decimal("0.120000"),
                default_tax_rate=Decimal("0.130000"),
            ),
            correlation_id,
        )

    resource = session.scalar(select(Resource).where(Resource.code == "MAT-001"))
    if resource is None:
        resource = resource_service.create_resource(
            session,
            ResourceCreate(
                code="MAT-001",
                name="Cemento Portland tipo GU",
                category="material",
                unit_id=sack.id,
                description="Cemento para hormigón preparado en obra",
            ),
            correlation_id,
        )
    price = session.scalar(
        select(ResourcePrice).where(
            ResourcePrice.resource_id == resource.id,
            ResourcePrice.source == "Proveedor demo Cuenca",
        )
    )
    if price is None:
        price = resource_service.add_price(
            session,
            resource.id,
            ResourcePriceCreate(
                amount_cents=870,
                source="Proveedor demo Cuenca",
                supplier="Ferretería local",
                canton_id=cuenca.id,
                captured_at=date(2026, 7, 30),
                valid_from=date(2026, 7, 1),
                tax_included=False,
                tax_rate=Decimal("0.130000"),
            ),
            correlation_id,
        )

    apu = session.scalar(select(Apu).where(Apu.code == "APU-001"))
    if apu is None:
        apu = apu_service.create_apu(
            session,
            ApuCreate(
                code="APU-001",
                name="Hormigón simple",
                description="Hormigón preparado en obra",
                output_unit_id=cubic_meter.id,
                base_date=date(2026, 7, 31),
                classification="cimentacion",
            ),
            correlation_id,
        )
    published_version = next((version for version in apu.versions if version.status == "published"), None)
    draft_version = apu.versions[-1]
    if published_version is None and not draft_version.components:
        apu = apu_service.add_component(
            session,
            apu.id,
            draft_version.id,
            ApuComponentCreate(
                resource_id=resource.id,
                resource_price_id=price.id,
                consumption_coefficient=Decimal("7.200000"),
                waste_rate=Decimal("0.050000"),
                performance=Decimal("12.000000"),
                sort_order=1,
                row_version=draft_version.row_version,
            ),
            correlation_id,
        )
        draft_version = apu.versions[-1]
    if published_version is None:
        published_version = apu_service.publish(
            session,
            apu.id,
            draft_version.id,
            PublishRequest(row_version=draft_version.row_version, reason="Datos demo"),
            correlation_id,
        )

    budget = session.scalar(
        select(Budget).where(
            Budget.project_id == project.id,
            Budget.code == "PRES-001",
            Budget.revision_number == 1,
        )
    )
    if budget is None:
        budget = budget_service.create_budget(
            session,
            BudgetCreate(
                project_id=project.id,
                code="PRES-001",
                name="Presupuesto Casa Bellavista",
                base_date=date(2026, 7, 31),
            ),
            correlation_id,
        )

    section = session.scalar(
        select(BudgetSection).where(
            BudgetSection.budget_id == budget.id,
            or_(
                BudgetSection.classification == "cimentacion",
                BudgetSection.code == "01",
            ),
        )
    )
    known_demo_graph = (
        project.code == DEMO_PROJECT_CODE
        and budget.code == "PRES-001"
        and budget.revision_number == 1
        and apu.code == "APU-001"
    )
    repaired_legacy_classification = False
    if known_demo_graph and apu.classification is None:
        apu.classification = "cimentacion"
        repaired_legacy_classification = True
    if (
        known_demo_graph
        and section is not None
        and section.code == "01"
        and section.classification is None
    ):
        section.classification = "cimentacion"
        repaired_legacy_classification = True
    if repaired_legacy_classification:
        session.commit()
    if budget.status == "draft" and section is None:
        budget = budget_service.add_section(
            session,
            budget.id,
            SectionCreate(
                classification="cimentacion",
                row_version=budget.row_version,
            ),
            correlation_id,
        )
        section = budget.sections[0]
    item = session.scalar(
        select(BudgetItem).where(BudgetItem.section_id == section.id, BudgetItem.code == "01.001")
    )
    if budget.status == "draft" and item is None:
        budget = budget_service.add_item(
            session,
            budget.id,
            section.id,
            ItemCreate(
                code="01.001",
                description="Hormigón simple",
                quantity=Decimal("2.500000"),
                apu_version_id=published_version.id,
                sort_order=1,
                row_version=budget.row_version,
            ),
            correlation_id,
        )
    adjustment = session.scalar(
        select(BudgetAdjustment).where(
            BudgetAdjustment.budget_id == budget.id,
            BudgetAdjustment.name == "Costos indirectos",
        )
    )
    if budget.status == "draft" and adjustment is None:
        budget = budget_service.add_adjustment(
            session,
            budget.id,
            AdjustmentCreate(
                name="Costos indirectos",
                cost_type="indirect",
                kind="percentage",
                rate=Decimal("0.120000"),
                base="direct",
                sort_order=1,
                row_version=budget.row_version,
            ),
            correlation_id,
        )
    if budget.status == "draft":
        budget = budget_service.publish_budget(
            session,
            budget.id,
            budget.row_version,
            correlation_id,
            "Datos demo",
        )
    return {"project_id": str(project.id), "apu_id": str(apu.id), "budget_id": str(budget.id)}


def main() -> None:
    with SessionLocal() as session:
        if os.getenv("SEED_DEMO", "false").lower() not in {"1", "true", "yes"}:
            seed_catalogs(session)
            seed_document_categories(session)
            template_service.seed_project_templates(session)
            return
        seeded = seed_demo(session)
        if workbook_path := os.getenv("REFERENCE_BUDGET_XLSX"):
            from app.imports.reference_budget import import_reference_budget

            import_reference_budget(
                session,
                workbook_path,
                UUID(seeded["project_id"]),
                uuid4(),
            )


if __name__ == "__main__":
    main()
