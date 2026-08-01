from sqlalchemy import func, select
from uuid import UUID, uuid4

from app.apus.models import Apu, ApuVersion
from app.budgets import service as budget_service
from app.budgets.models import Budget
from app.core.seed import seed_demo
from app.projects.models import Project, Unit
from app.resources.models import Resource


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
        ProjectCreate(code="PRJ-001", name="Inicio parcial", base_date=date(2026, 7, 31)),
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
