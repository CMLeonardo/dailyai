"""Shared FastAPI dependencies.

`current_user` is the single place that decides who is calling. Personal phase (no login):
the owner, reachable only through the compose network and the Tailscale tailnet. The login
phase replaces it with the JWT user, without touching the routes.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import User
from api.services.digests import owner
from api.services.study import utc_now


def get_clock() -> Callable[[], datetime]:
    return utc_now


def current_user(session: Annotated[Session, Depends(get_session)]) -> User:
    user = owner(session)
    if user is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="Nenhum usuário cadastrado."
        )
    return user


DbSession = Annotated[Session, Depends(get_session)]
CurrentUser = Annotated[User, Depends(current_user)]
Clock = Annotated[Callable[[], datetime], Depends(get_clock)]
