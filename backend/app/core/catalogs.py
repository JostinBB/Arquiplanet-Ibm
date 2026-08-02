from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.catalog_models import WorkClassification


WORK_CLASSIFICATIONS = {
    "preliminares": ("OBRAS PRELIMINARES", "PRE"),
    "drenes_subdrenes": ("DRENES Y SUBDRENES", "DRE"),
    "hidrosanitarias": ("OBRAS HIDROSANITARIAS", "HID"),
    "cimentacion": ("CIMENTACIÓN", "CIM"),
    "estructura_metalica": ("ESTRUCTURA METÁLICA", "MET"),
    "mamposteria": ("MAMPOSTERÍA", "MAM"),
    "acabados": ("ACABADOS", "ACA"),
    "electrico": ("SISTEMA ELÉCTRICO", "ELE"),
    "exteriores": ("EXTERIORES", "EXT"),
}


def classification_label(key: str) -> str:
    return WORK_CLASSIFICATIONS[key][0]


def work_classification(session: Session, key: str) -> WorkClassification:
    """Return the seeded normalized classification row for a public catalog key."""
    value = session.scalar(select(WorkClassification).where(WorkClassification.key == key))
    if value is None:
        raise RuntimeError(f"Missing seeded work classification: {key}")
    return value
