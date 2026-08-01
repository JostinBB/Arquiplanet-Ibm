from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import CodeCounter


def next_code(session: Session, namespace: str, prefix: str) -> str:
    counter = session.scalar(
        select(CodeCounter)
        .where(CodeCounter.namespace == namespace)
        .with_for_update()
    )
    if counter is None:
        counter = CodeCounter(namespace=namespace, next_value=2)
        session.add(counter)
        value = 1
    else:
        value = counter.next_value
        counter.next_value += 1
    session.flush()
    return f"{prefix}-{value:04d}"
