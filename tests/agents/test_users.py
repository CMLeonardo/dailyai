from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from agents.orchestrator.users import UserError, add_user, list_users


def test_add_and_list_owner(sqlite_session_factory: Callable[[], Session]) -> None:
    user = add_user(
        sqlite_session_factory, name="  Dono  ", timezone="America/Sao_Paulo", push_hour=9
    )
    assert (user.name, user.timezone, user.push_hour) == ("Dono", "America/Sao_Paulo", 9)
    assert user.email is None and user.password_hash is None  # login phase
    assert [u.name for u in list_users(sqlite_session_factory)] == ["Dono"]


@pytest.mark.parametrize(
    ("name", "timezone", "hour", "message"),
    [
        ("", "America/Sao_Paulo", 9, "name"),
        ("Dono", "Mars/Olympus", 9, "timezone"),
        ("Dono", "America/Sao_Paulo", 24, "push hour"),
    ],
)
def test_invalid_user_is_rejected(
    sqlite_session_factory: Callable[[], Session], name: str, timezone: str, hour: int, message: str
) -> None:
    with pytest.raises(UserError, match=message):
        add_user(sqlite_session_factory, name=name, timezone=timezone, push_hour=hour)
