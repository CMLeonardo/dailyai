from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.models import StudySession, User


@pytest.mark.integration
def test_only_one_open_session_per_user(pg_session_factory: Callable[[], Session]) -> None:
    now = datetime(2026, 11, 25, 12, tzinfo=UTC)
    with pg_session_factory() as session:
        user = User(name="Dono", timezone="America/Sao_Paulo", push_hour=9, created_at=now)
        session.add(user)
        session.flush()
        session.add(StudySession(user_id=user.id, started_at=now, local_day=now.date()))
        session.flush()
        session.add(StudySession(user_id=user.id, started_at=now, local_day=now.date()))
        with pytest.raises(IntegrityError):
            session.flush()
