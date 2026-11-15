import re

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.models import CodeCounter


def _insert_for(session: Session):
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        return postgresql_insert
    if dialect == "sqlite":
        return sqlite_insert
    raise RuntimeError(f"Unsupported code-counter dialect: {dialect}")


def next_number(session: Session, namespace: str) -> int:
    insert = _insert_for(session)
    statement = (
        insert(CodeCounter)
        .values(namespace=namespace, next_value=2)
        .on_conflict_do_update(
            index_elements=[CodeCounter.namespace],
            set_={"next_value": CodeCounter.next_value + 1},
        )
        .returning(CodeCounter.next_value)
    )
    next_value = session.scalar(statement)
    return next_value - 1


def internal_code(prefix: str, display_number: int) -> str:
    return f"{prefix}-{display_number:04d}"


def next_code(session: Session, namespace: str, prefix: str) -> str:
    return internal_code(prefix, next_number(session, namespace))


def reconcile_code(session: Session, namespace: str, prefix: str, code: str) -> None:
    match = re.fullmatch(rf"{re.escape(prefix)}-(\d+)", code)
    if not match:
        return

    next_value = int(match.group(1)) + 1
    insert = _insert_for(session)
    session.execute(
        insert(CodeCounter)
        .values(namespace=namespace, next_value=next_value)
        .on_conflict_do_update(
            index_elements=[CodeCounter.namespace],
            set_={
                "next_value": case(
                    (CodeCounter.next_value < next_value, next_value),
                    else_=CodeCounter.next_value,
                )
            },
        )
    )
