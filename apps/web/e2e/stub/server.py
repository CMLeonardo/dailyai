"""Stub of the DailyAI API for the web E2E tests (no database, no AI).

GET  /digests/today  -> fixture pill (mode "ready") or 404 (mode "missing")
POST /__mode/<mode>  -> switches the mode (used by the Playwright tests)
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/digests/today":
            if State.mode == "ready":
                self._send(200, PILL)
            else:
                self._send(404, {"detail": "Nenhuma pílula pronta para hoje."})
        else:
            self._send(404, {"detail": "not found"})

    def do_POST(self) -> None:
        if self.path.startswith("/__mode/"):
            State.mode = self.path.rsplit("/", 1)[1]
            self._send(200, {"mode": State.mode})
        else:
            self._send(404, {"detail": "not found"})

    def log_message(self, *args: object) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()  # noqa: S104
