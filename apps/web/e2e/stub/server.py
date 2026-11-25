"""Stub of the DailyAI API for the web E2E tests (no database, no AI).

GET  /digests/today  -> fixture pill (mode "ready") or 404 (mode "missing")
POST /__mode/<mode>  -> switches the mode (used by the Playwright tests)
POST /__reset        -> clears the study state
POST /__autoclosed   -> adds a 240-minute session closed automatically yesterday
/study/...           -> simplified study API: a finished session always counts 20 minutes
"""

import json
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

PILL = {
    "date": "2026-11-08",
    "status": "ready",
    "total_minutes": 38,
    "opening": "O destaque de hoje é como times colocam agentes em produção com segurança.",
    "generated_at": "2026-11-08T08:00:00+00:00",
    "items": [
        {
            "position": 1,
            "title": "Agents in production",
            "url": "https://example.com/agents",
            "source": "infoq",
            "format": "text",
            "format_label": "texto",
            "minutes": 10,
            "topic": "ai_agents",
            "topic_label": "Agentes de IA",
            "level": "intermediate",
            "level_label": "intermediário",
            "language": "en",
            "summary": "Como um time levou agentes para produção com contratos de ferramentas.",
            "reason": "Caso real e aplicável.",
            "consumed_at": None,
        },
        {
            "position": 2,
            "title": "Architecture talk",
            "url": "https://example.com/talk",
            "source": "yt-goto",
            "format": "video",
            "format_label": "vídeo",
            "minutes": 20,
            "topic": "software_engineering",
            "topic_label": "Engenharia de software",
            "level": "advanced",
            "level_label": "avançado",
            "language": "en",
            "summary": "Palestra sobre arquitetura sociotécnica.",
            "reason": "Profundidade em arquitetura.",
            "consumed_at": None,
        },
        {
            "position": 3,
            "title": "New model release",
            "url": "https://example.com/model",
            "source": "openai-news",
            "format": "text",
            "format_label": "texto",
            "minutes": 8,
            "topic": "ai_evolution",
            "topic_label": "Evolução da IA",
            "level": "basic",
            "level_label": "básico",
            "language": "en",
            "summary": "Novo modelo com contexto longo.",
            "reason": "Lançamento importante do dia.",
            "consumed_at": None,
        },
    ],
}


class State:
    mode = "ready"
    sessions: ClassVar[list[dict[str, Any]]] = []
    record = 0


FINISH_MINUTES = 20


def _today() -> date:
    return datetime.now(UTC).date()


def _minutes_on(day: date) -> int:
    return sum(s["minutes"] or 0 for s in State.sessions if s["local_day"] == day.isoformat())


def _streak() -> dict[str, Any]:
    today = _minutes_on(_today())
    yesterday = _minutes_on(_today() - timedelta(days=1))
    current = (1 if yesterday >= 15 else 0) + (1 if today >= 15 else 0)
    State.record = max(State.record, current)
    studied = any(s["minutes"] for s in State.sessions)
    return {
        "current": current,
        "record": State.record,
        "state": "active" if current else ("reset" if studied else "none"),
        "days_without_study": 0,
        "days_left_to_lose": None,
        "today_minutes": today,
        "today_valid": today >= 15,
        "last_valid_day": None,
    }


def _history(days: int) -> dict[str, Any]:
    window = [_today() - timedelta(days=days - 1 - i) for i in range(days)]
    rows: list[dict[str, Any]] = [
        {
            "day": d.isoformat(),
            "minutes": _minutes_on(d),
            "valid": _minutes_on(d) >= 15,
            "topics": [],
        }
        for d in window
    ]
    total = sum(r["minutes"] for r in rows)
    return {"days": rows, "total_minutes": total, "total_hours": round(total / 60, 1), "topics": []}


def _new_session(**fields: Any) -> dict[str, Any]:
    session = {
        "id": len(State.sessions) + 1,
        "started_at": datetime.now(UTC).isoformat(),
        "ended_at": None,
        "minutes": None,
        "local_day": _today().isoformat(),
        "auto_closed": False,
        "edited": False,
        "topics": [],
        **fields,
    }
    State.sessions.append(session)
    return session


def _open() -> dict[str, Any] | None:
    return next((s for s in State.sessions if s["ended_at"] is None), None)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(length) or b"{}") if length else {}
        return data if isinstance(data, dict) else {}

    def do_GET(self) -> None:
        if self.path == "/study/streak":
            self._send(200, _streak())
            return
        if self.path == "/study/sessions/open":
            self._send(200, {"session": _open()})
            return
        if self.path.startswith("/study/history"):
            days = int(self.path.split("days=")[1]) if "days=" in self.path else 90
            self._send(200, _history(days))
            return
        if self.path.startswith("/study/sessions"):
            self._send(200, {"sessions": list(reversed(State.sessions))})
            return
        if self.path == "/digests/today":
            if State.mode == "ready":
                self._send(200, PILL)
            else:
                self._send(404, {"detail": "Nenhuma pílula pronta para hoje."})
        else:
            self._send(404, {"detail": "not found"})

    def do_PATCH(self) -> None:
        session_id = int(self.path.rsplit("/", 1)[1])
        session: dict[str, Any] | None = next(
            (s for s in State.sessions if s["id"] == session_id), None
        )
        if session is None:
            self._send(404, {"detail": "Sessão de estudo não encontrada."})
            return
        session["minutes"] = int(self._body().get("minutes", 0))
        session["edited"] = True
        self._send(200, {"session": session, "streak": _streak()})

    def do_POST(self) -> None:
        if self.path == "/__reset":
            State.sessions = []
            State.record = 0
            self._send(200, {"ok": True})
            return
        if self.path == "/__autoclosed":
            yesterday = (_today() - timedelta(days=1)).isoformat()
            session = _new_session(
                local_day=yesterday,
                ended_at=datetime.now(UTC).isoformat(),
                minutes=240,
                auto_closed=True,
            )
            self._send(200, {"session": session})
            return
        if self.path == "/study/sessions/start":
            existing = _open()
            if existing is not None:
                self._send(200, {"session": existing, "created": False})
            else:
                self._send(201, {"session": _new_session(), "created": True})
            return
        if self.path.startswith("/study/sessions/") and self.path.endswith("/finish"):
            session_id = int(self.path.split("/")[3])
            target: dict[str, Any] | None = next(
                (s for s in State.sessions if s["id"] == session_id), None
            )
            if target is None:
                self._send(404, {"detail": "Sessão de estudo não encontrada."})
                return
            target["ended_at"] = datetime.now(UTC).isoformat()
            target["minutes"] = FINISH_MINUTES
            target["topics"] = list(self._body().get("topics", []))
            self._send(200, {"session": target, "streak": _streak()})
            return
        if self.path.startswith("/__mode/"):
            State.mode = self.path.rsplit("/", 1)[1]
            self._send(200, {"mode": State.mode})
        else:
            self._send(404, {"detail": "not found"})

    def log_message(self, *args: object) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()  # noqa: S104
