from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.catalogs import WORK_CLASSIFICATIONS, classification_label
from app.core.codes import next_code
from app.core.models import Base


def test_classification_catalog_has_the_nine_official_sections():
    assert list(WORK_CLASSIFICATIONS) == [
        "preliminares",
        "drenes_subdrenes",
        "hidrosanitarias",
        "cimentacion",
        "estructura_metalica",
        "mamposteria",
        "acabados",
        "electrico",
        "exteriores",
    ]


def test_classification_label_returns_the_official_label():
    assert classification_label("cimentacion") == "CIMENTACIÓN"


def test_next_code_increments_within_its_namespace(session):
    assert next_code(session, "resource:material", "MAT") == "MAT-0001"
    assert next_code(session, "resource:material", "MAT") == "MAT-0002"
    assert next_code(session, "resource:labor", "MO") == "MO-0001"


def test_first_concurrent_allocations_are_unique(tmp_path, monkeypatch):
    database_path = tmp_path / "code-counters.db"
    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(engine)
    start_barrier = Barrier(2)
    missing_counter_barrier = Barrier(2)
    original_scalar = Session.scalar

    def synchronize_missing_counter(self, statement, *args, **kwargs):
        counter = original_scalar(self, statement, *args, **kwargs)
        if counter is None:
            missing_counter_barrier.wait()
        return counter

    monkeypatch.setattr(Session, "scalar", synchronize_missing_counter)

    def allocate() -> str:
        with Session(engine) as allocation_session:
            start_barrier.wait()
            code = next_code(allocation_session, "resource:material", "MAT")
            allocation_session.commit()
            return code

    with ThreadPoolExecutor(max_workers=2) as executor:
        codes = list(executor.map(lambda _: allocate(), range(2)))

    assert sorted(codes) == ["MAT-0001", "MAT-0002"]
    engine.dispose()
