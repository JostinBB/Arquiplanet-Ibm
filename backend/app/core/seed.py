import os
from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apus import service as apu_service
from app.apus.models import Apu, ApuVersion
from app.apus.schemas import ApuComponentCreate, ApuCreate, PublishRequest
from app.budgets import service as budget_service
from app.budgets.models import Budget
from app.budgets.schemas import AdjustmentCreate, BudgetCreate, ItemCreate, SectionCreate
from app.core.database import SessionLocal
from app.projects import service as project_service
from app.projects.models import Project
from app.projects.schemas import ProjectCreate, UnitCreate
from app.resources import service as resource_service
from app.resources.schemas import ResourceCreate, ResourcePriceCreate


DEMO_PROJECT_CODE = "PRJ-001"


def seed_demo(session: Session) -> dict[str, str]:
    existing = session.scalar(select(Project).where(Project.code == DEMO_PROJECT_CODE))
    if existing:
        apu = session.scalar(select(Apu).where(Apu.code == "APU-001"))
        budget = session.scalar(select(Budget).where(Budget.project_id == existing.id))
        return {"project_id": str(existing.id), "apu_id": str(apu.id), "budget_id": str(budget.id)}

    correlation_id = uuid4()
    sack = project_service.create_unit(
        session,
        UnitCreate(code="saco", name="Saco de 50 kg", symbol="saco", dimension="mass", display_precision=3),
        correlation_id,
    )
    cubic_meter = project_service.create_unit(
        session,
        UnitCreate(code="m3", name="Metro cúbico", symbol="m³", dimension="volume", display_precision=3),
        correlation_id,
    )
    project = project_service.create_project(
        session,
        ProjectCreate(
            code=DEMO_PROJECT_CODE,
            name="Casa Bellavista",
            description="Vivienda unifamiliar de demostración",
            country="Ecuador",
            province="Azuay",
            canton="Cuenca",
            parish="Sayausí",
            currency="USD",
            base_date=date(2026, 7, 31),
            default_indirect_rate=Decimal("0.120000"),
            default_tax_rate=Decimal("0.130000"),
        ),
        correlation_id,
    )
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
    price = resource_service.add_price(
        session,
        resource.id,
        ResourcePriceCreate(
            amount_cents=870,
            source="Proveedor demo Cuenca",
            supplier="Ferretería local",
            country="Ecuador",
            province="Azuay",
            canton="Cuenca",
            captured_at=date(2026, 7, 30),
            valid_from=date(2026, 7, 1),
            tax_included=False,
            tax_rate=Decimal("0.130000"),
        ),
        correlation_id,
    )
    apu = apu_service.create_apu(
        session,
        ApuCreate(
            code="APU-001",
            name="Hormigón simple",
            description="Hormigón preparado en obra",
            output_unit_id=cubic_meter.id,
            base_date=date(2026, 7, 31),
        ),
        correlation_id,
    )
    version = apu.versions[0]
    apu = apu_service.add_component(
        session,
        apu.id,
        version.id,
        ApuComponentCreate(
            resource_id=resource.id,
            resource_price_id=price.id,
            consumption_coefficient=Decimal("7.200000"),
            waste_rate=Decimal("0.050000"),
            performance=Decimal("12.000000"),
            sort_order=1,
            row_version=version.row_version,
        ),
        correlation_id,
    )
    version = apu.versions[0]
    published_version: ApuVersion = apu_service.publish(
        session,
        apu.id,
        version.id,
        PublishRequest(row_version=version.row_version, reason="Datos demo"),
        correlation_id,
    )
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
    budget = budget_service.add_section(
        session,
        budget.id,
        SectionCreate(code="01", name="Obra gris", sort_order=1, row_version=budget.row_version),
        correlation_id,
    )
    section = budget.sections[0]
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
    budget = budget_service.add_adjustment(
        session,
        budget.id,
        AdjustmentCreate(
            name="Costos indirectos",
            kind="percentage",
            rate=Decimal("0.120000"),
            base="direct",
            sort_order=1,
            row_version=budget.row_version,
        ),
        correlation_id,
    )
    budget = budget_service.publish_budget(
        session,
        budget.id,
        budget.row_version,
        correlation_id,
        "Datos demo",
    )
    return {"project_id": str(project.id), "apu_id": str(apu.id), "budget_id": str(budget.id)}


def main() -> None:
    if os.getenv("SEED_DEMO", "false").lower() not in {"1", "true", "yes"}:
        return
    with SessionLocal() as session:
        seed_demo(session)


if __name__ == "__main__":
    main()
