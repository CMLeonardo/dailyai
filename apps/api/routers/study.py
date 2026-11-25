"""Study sessions and streak (ofensiva) endpoints. Internal network only (see api.deps)."""

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from api.deps import Clock, CurrentUser, DbSession
from api.services import study

router = APIRouter(prefix="/study", tags=["study"])


class FinishBody(BaseModel):
    topics: list[str] = Field(default_factory=list, max_length=5)


class CorrectBody(BaseModel):
    minutes: int


def _http_error(exc: study.StudyError) -> HTTPException:
    code = (
        status.HTTP_404_NOT_FOUND
        if exc.code == "not_found"
        else status.HTTP_422_UNPROCESSABLE_CONTENT
    )
    return HTTPException(code, detail=exc.message)


@router.get("/sessions")
def list_sessions(
    db: DbSession,
    user: CurrentUser,
    clock: Clock,
    days: int = Query(default=14, ge=1, le=90),
) -> dict[str, Any]:
    if study.auto_close_stale(db, user, clock()):
        study.recompute_streak(db, user, clock())
        db.commit()
    return {
        "sessions": [study.session_view(s) for s in study.recent_sessions(db, user, clock(), days)]
    }


@router.get("/sessions/open")
def get_open(db: DbSession, user: CurrentUser, clock: Clock) -> dict[str, Any]:
    if study.auto_close_stale(db, user, clock()):
        study.recompute_streak(db, user, clock())
        db.commit()
    session = study.open_session(db, user)
    return {"session": study.session_view(session) if session else None}


@router.post("/sessions/start")
def start(db: DbSession, user: CurrentUser, clock: Clock, response: Response) -> dict[str, Any]:
    session, created = study.start_session(db, user, clock())
    db.commit()
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"session": study.session_view(session), "created": created}


@router.post("/sessions/{session_id}/finish")
def finish(
    session_id: int, body: FinishBody, db: DbSession, user: CurrentUser, clock: Clock
) -> dict[str, Any]:
    try:
        session = study.finish_session(db, user, session_id, body.topics, clock())
    except study.StudyError as exc:
        db.rollback()
        raise _http_error(exc) from exc
    state = study.recompute_streak(db, user, clock())
    db.commit()
    return {"session": study.session_view(session), "streak": study.streak_view(state)}


@router.patch("/sessions/{session_id}")
def correct(
    session_id: int, body: CorrectBody, db: DbSession, user: CurrentUser, clock: Clock
) -> dict[str, Any]:
    try:
        session = study.correct_session(db, user, session_id, body.minutes, clock())
    except study.StudyError as exc:
        db.rollback()
        raise _http_error(exc) from exc
    state = study.recompute_streak(db, user, clock())
    db.commit()
    return {"session": study.session_view(session), "streak": study.streak_view(state)}


@router.get("/streak")
def get_streak(db: DbSession, user: CurrentUser, clock: Clock) -> dict[str, Any]:
    study.auto_close_stale(db, user, clock())
    state = study.recompute_streak(db, user, clock())
    db.commit()
    return study.streak_view(state)


@router.get("/history")
def get_history(
    db: DbSession,
    user: CurrentUser,
    clock: Clock,
    days: int = Query(default=90, ge=1, le=366),
) -> dict[str, Any]:
    return study.history(db, user, clock(), days)
