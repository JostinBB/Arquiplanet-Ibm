from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.core.models import AuditEvent
from app.main import create_app


def test_validation_error_has_stable_spanish_contract():
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/audit", params={"entity_id": "not-a-uuid"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Los datos enviados no son válidos."
    assert error["correlation_id"]


def test_domain_error_uses_registered_handler():
    app = create_app()

    @app.get("/test-domain-error")
    def raise_domain_error():
        raise DomainError(
            "PUBLISHING_BLOCKED",
            "El registro está incompleto.",
            field="components",
        )

    with TestClient(app) as client:
        response = client.get("/test-domain-error")

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "PUBLISHING_BLOCKED",
        "message": "El registro está incompleto.",
        "field": "components",
        "correlation_id": response.headers["x-correlation-id"],
    }


def test_audit_is_rolled_back_with_failed_mutation(session):
    entity_id = uuid4()
    correlation_id = uuid4()

    with pytest.raises(DomainError):
        try:
            write_audit_event(
                session,
                entity_type="resource",
                entity_id=entity_id,
                action="create",
                before=None,
                after={"code": "MAT-001"},
                correlation_id=correlation_id,
            )
            session.flush()
            raise DomainError("INVALID_OPERATION", "Operación inválida.")
        except DomainError:
            session.rollback()
            raise

    assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
