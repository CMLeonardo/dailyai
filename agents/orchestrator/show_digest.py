"""Prints a pill in Portuguese (today's, in the user's timezone, by default).

python -m agents.orchestrator.show_digest [--date YYYY-MM-DD]
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy.orm import sessionmaker

from api.db import get_engine
from api.services.digests import digest_view, find_digest, local_today, owner


def render(view: dict[str, Any]) -> str:
    lines = [f"Pílula de {view['date']} · {view['total_minutes']} min", ""]
    if view["opening"]:
        lines += [view["opening"], ""]
    for item in view["items"]:
        lines.append(
            f"{item['position']}. {item['title']}"
            f"  [{item['format_label']} · {item['minutes']} min · {item['topic_label']}"
            f" · {item['level_label']} · {item['source']}]"
        )
        lines.append(f"   {item['summary']}")
        lines.append(f"   Por quê: {item['reason']}")
        lines.append(f"   {item['url']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show a daily pill.")
    parser.add_argument("--date", type=date.fromisoformat)
    args = parser.parse_args(argv)
    with sessionmaker(get_engine())() as session:
        user = owner(session)
        if user is None:
            print("nenhum usuário cadastrado", file=sys.stderr)
            return 1
        day = args.date or local_today(user.timezone)
        digest = find_digest(session, user.id, day)
        if digest is None:
            print(f"nenhuma pílula para {day}", file=sys.stderr)
            return 1
        if digest.status != "ready":
            print(f"a pílula de {day} falhou: {digest.error}", file=sys.stderr)
            return 1
        sys.stdout.write(render(digest_view(digest)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
