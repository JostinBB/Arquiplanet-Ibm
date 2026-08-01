from sqlalchemy import func, select

from app.apus.models import Apu, ApuVersion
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
