"""Users of the personal phase (normally just the owner).

    python -m agents.orchestrator.users add --name "Seu nome"
        [--timezone America/Sao_Paulo] [--push-hour 9]
    python -m agents.orchestrator.users list

E-mail and password come with the login phase; they are not asked for here.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from api.db import get_engine
from api.models import User
from api.models.user import DEFAULT_TIMEZONE


class UserError(ValueError):
    pass


def add_user(
    session_factory: Callable[[], Session], *, name: str, timezone: str, push_hour: int
) -> User:
    name = name.strip()
    if not name or len(name) > 100:
        raise UserError("name must have 1-100 characters")
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise UserError(f"unknown timezone: {timezone}") from exc
    if not 0 <= push_hour <= 23:
        raise UserError("push hour must be between 0 and 23")
    with session_factory() as session:
        user = User(name=name, timezone=timezone, push_hour=push_hour, created_at=datetime.now(UTC))
        session.add(user)
        session.commit()
        session.refresh(user)
        session.expunge(user)
        return user


def list_users(session_factory: Callable[[], Session]) -> list[User]:
    with session_factory() as session:
        users = list(session.scalars(select(User).order_by(User.id)))
        for user in users:
            session.expunge(user)
        return users


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage DailyAI users.")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add")
    add.add_argument("--name", required=True)
    add.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    add.add_argument("--push-hour", type=int, default=9)
    sub.add_parser("list")
    args = parser.parse_args(argv)

    session_factory = sessionmaker(get_engine(), expire_on_commit=False)
    if args.command == "add":
        try:
            user = add_user(
                session_factory, name=args.name, timezone=args.timezone, push_hour=args.push_hour
            )
        except UserError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
        print(f"usuário {user.id} criado: {user.name} ({user.timezone}, push às {user.push_hour}h)")
        return 0
    for user in list_users(session_factory):
        print(f"{user.id}: {user.name} ({user.timezone}, push às {user.push_hour}h)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
