from sqlalchemy import func, select
from uuid import UUID, uuid4

from app.apus.models import Apu, ApuVersion
from app.budgets import service as budget_service
from app.budgets.models import Budget, BudgetSection
from app.core.seed import seed_demo
from app.projects.models import Project, Unit
from app.resources.models import Resource
from app.locations import repository as location_repository


def test_demo_seed_is_complete_and_idempotent(session):
    first = seed_demo(session)
    second = seed_demo(session)

    assert first == second
    assert session.scalar(select(func.count()).select_from(Project)) == 1
    assert session.scalar(select(func.count()).select_from(Unit)) == 2
    assert session.scalar(select(func.count()).select_from(Resource)) == 1
    assert session.scalar(select(func.count()).select_from(Apu)) == 1
    assert session.scalar(select(ApuVersion.status)) == "published"
    assert session.scalar(select(Budget.status)) == "published"
    assert session.scalar(select(Budget.total_cents)) == 18416


def test_demo_seed_recovers_from_project_only_partial_state(session):
    from uuid import uuid4
    from app.projects.schemas import ProjectCreate
    from app.projects import service as project_service
    from datetime import date

    project_service.create_project(
        session,
        ProjectCreate(
            code="PRJ-001", name="Inicio parcial", base_date=date(2026, 7, 31),
            canton_id=location_repository.cuenca(session).id,
        ),
        uuid4(),
    )

    result = seed_demo(session)
    assert result["project_id"]
    assert session.scalar(select(ApuVersion.status)) == "published"
    assert session.scalar(select(Budget.status)) == "published"


def test_demo_seed_never_publishes_a_user_revision(session):
    first = seed_demo(session)
    revision = budget_service.duplicate_budget(
        session,
        UUID(first["budget_id"]),
        uuid4(),
        "Revisión del usuario",
    )
    assert revision.revision_number == 2
    assert revision.status == "draft"

    second = seed_demo(session)
    session.refresh(revision)

    assert second["budget_id"] == first["budget_id"]
    assert revision.status == "draft"


def test_demo_seed_repairs_only_its_known_legacy_classifications(session):
    seeded = seed_demo(session)
    apu = session.get(Apu, UUID(seeded["apu_id"]))
    budget = session.get(Budget, UUID(seeded["budget_id"]))
    section = session.scalar(select(BudgetSection).where(BudgetSection.budget_id == budget.id))
    version = apu.versions[0]
    original = {
        "apu_id": apu.id,
        "section_id": section.id,
        "version_id": version.id,
        "unit_price_cents": version.unit_price_cents,
        "total_cents": budget.total_cents,
    }
    apu.classification = None
    section.classification = None
    section.code = "01"
    session.commit()

    repaired = seed_demo(session)
    session.refresh(apu)
    session.refresh(section)
    session.refresh(budget)

    assert repaired == seeded
    assert apu.classification == "cimentacion"
    assert section.classification == "cimentacion"
    assert section.code == "01"
    assert apu.id == original["apu_id"]
    assert section.id == original["section_id"]
    assert version.id == original["version_id"]
    assert version.unit_price_cents == original["unit_price_cents"]
    assert budget.total_cents == original["total_cents"]
