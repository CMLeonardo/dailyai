"""Daily pill endpoints.

Personal phase, before login: reachable only inside the compose network (no published
ports) and returns the owner's pill. Authentication (JWT + refresh cookie) and per-user
scoping arrive with the login phase.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.db import get_session
from api.services.digests import today_view

router = APIRouter(prefix="/digests", tags=["digests"])


@router.get("/today")
def get_today(session: Annotated[Session, Depends(get_session)]) -> dict[str, Any]:
    view = today_view(session)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nenhuma pílula pronta para hoje.")
    return view
