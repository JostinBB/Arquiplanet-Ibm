from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.documents.models import DocumentCategory


DOCUMENT_CATEGORIES: dict[str, tuple[str, str]] = {
    "cad": ("Planos CAD", "Planos DWG, DXF y otros archivos de dibujo técnico."),
    "bim": ("Modelos BIM/Revit", "Modelos RVT, RFA, IFC, NWC y NWD."),
    "costs": ("Presupuestos y costos", "Presupuestos, APUs, cotizaciones y análisis de precios."),
    "reports": ("Memorias e informes", "Memorias técnicas, informes y especificaciones."),
    "legal": ("Contratos y permisos", "Contratos, licencias, permisos y documentos legales."),
    "survey": ("Topografía y estudios", "Levantamientos, suelos y estudios del terreno."),
    "media": ("Fotos y renders", "Fotografías de obra, renders, recorridos y videos."),
    "schedule": ("Cronogramas", "Cronogramas, planificación y reportes de avance."),
    "deliverables": ("Entregables", "Versiones aprobadas y archivos entregados."),
    "other": ("Otros", "Archivos de la obra que no pertenecen a otra categoría."),
}


def document_category_id(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:document-category:{key.casefold()}")


def seed_document_categories(session: Session) -> None:
    try:
        existing = {
            category.key: category
            for category in session.scalars(select(DocumentCategory)).all()
        }
        for sort_order, (key, (name, description)) in enumerate(
            DOCUMENT_CATEGORIES.items(), start=1
        ):
            category = existing.get(key)
            if category is None:
                session.add(
                    DocumentCategory(
                        id=document_category_id(key),
                        key=key,
                        name=name,
                        description=description,
                        sort_order=sort_order,
                        is_active=True,
                    )
                )
            else:
                category.name = name
                category.description = description
                category.sort_order = sort_order
        session.commit()
    except Exception:
        session.rollback()
        raise
