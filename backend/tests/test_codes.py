from app.core.catalogs import WORK_CLASSIFICATIONS, classification_label
from app.core.codes import next_code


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
