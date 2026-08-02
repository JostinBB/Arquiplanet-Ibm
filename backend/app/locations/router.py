from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.locations import repository
from app.locations.schemas import CantonRead, ParishRead


router = APIRouter(prefix="/locations", tags=["locations"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/cantons", response_model=list[CantonRead])
def cantons(
    session: SessionDependency,
    province: Annotated[str, Query(min_length=1)] = "Azuay",
):
    return repository.list_cantons(session, province)


@router.get("/cantons/{canton_id}/parishes", response_model=list[ParishRead])
def parishes(canton_id: UUID, session: SessionDependency):
    return repository.list_parishes(session, canton_id)
