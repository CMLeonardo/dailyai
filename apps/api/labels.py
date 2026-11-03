"""Portuguese labels for the codes stored in the database (topics, levels, formats)."""

TOPIC_LABELS = {
    "ai_evolution": "Evolução da IA",
    "ai_agents": "Agentes de IA",
    "software_engineering": "Engenharia de software",
    "software_development": "Desenvolvimento de software",
    "emerging_methods": "Metodologias emergentes",
}
LEVEL_LABELS = {"basic": "básico", "intermediate": "intermediário", "advanced": "avançado"}
FORMAT_LABELS = {"text": "texto", "video": "vídeo", "paper": "paper"}


def topic_label(code: str | None) -> str:
    return TOPIC_LABELS.get(code or "", code or "")


def level_label(code: str | None) -> str:
    return LEVEL_LABELS.get(code or "", code or "")


def format_label(code: str | None) -> str:
    return FORMAT_LABELS.get(code or "", code or "")
