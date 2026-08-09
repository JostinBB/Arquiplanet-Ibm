from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from app.core.errors import DomainError
from app.inventory import repository as inventory_repository
from app.projects import repository as project_repository
from app.resources import repository as resource_repository
from app.schedules import repository as schedule_repository
from app.schedules import service as schedule_service


ID_1 = UUID("00000000-0000-0000-0000-000000000001")
ID_2 = UUID("00000000-0000-0000-0000-000000000002")


class _Rows:
    def all(self):
        return []


class _CapturingSession:
    def __init__(self):
        self.statements = []

    def scalar(self, statement):
        self.statements.append(statement)
        return None

    def scalars(self, statement):
        self.statements.append(statement)
        return _Rows()


def _postgres_sql(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def test_project_locks_only_projects_even_with_joined_location_eagerloads():
    repository_session = _CapturingSession()
    project_repository.get_project(repository_session, ID_1, for_update=True)

    service_session = _CapturingSession()
    with pytest.raises(DomainError, match="proyecto"):
        schedule_service._require_active_project(
            service_session,
            ID_1,
            for_update=True,
        )

    for statement in (
        repository_session.statements[0],
        service_session.statements[0],
    ):
        sql = _postgres_sql(statement)
        assert "LEFT OUTER JOIN" in sql
        assert "FOR UPDATE OF projects" in sql


@pytest.mark.parametrize(
    ("query", "locked_table"),
    [
        (
            lambda session: schedule_repository.get_calendar(
                session, ID_1, for_update=True
            ),
            "work_calendars",
        ),
        (
            lambda session: schedule_repository.get_schedule(
                session, ID_1, for_update=True
            ),
            "schedules",
        ),
        (
            lambda session: schedule_repository.get_activity(
                session, ID_1, ID_2, for_update=True
            ),
            "schedule_activities",
        ),
        (
            lambda session: schedule_repository.get_weekly_plan(
                session, ID_1, ID_2, for_update=True
            ),
            "weekly_plans",
        ),
    ],
)
def test_schedule_row_locks_name_the_owned_table(query, locked_table):
    session = _CapturingSession()

    query(session)

    assert f"FOR UPDATE OF {locked_table}" in _postgres_sql(session.statements[0])


@pytest.mark.parametrize(
    ("query", "locked_table"),
    [
        (
            lambda session: inventory_repository.get_warehouse(
                session, ID_1, for_update=True
            ),
            "warehouses",
        ),
        (
            lambda session: inventory_repository.get_document(
                session, ID_1, for_update=True
            ),
            "inventory_documents",
        ),
        (
            lambda session: inventory_repository.lock_warehouses(session, {ID_1}),
            "warehouses",
        ),
        (
            lambda session: inventory_repository.lock_resources(session, {ID_1}),
            "resources",
        ),
        (
            lambda session: resource_repository.get_resource(
                session, ID_1, for_update=True
            ),
            "resources",
        ),
    ],
)
def test_inventory_row_locks_name_the_owned_table(query, locked_table):
    session = _CapturingSession()

    query(session)

    assert f"FOR UPDATE OF {locked_table}" in _postgres_sql(session.statements[0])
