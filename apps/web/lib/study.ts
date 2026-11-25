// Shapes of the /study API (apps/api/services/study.py) and study helpers.

export type StreakState = "none" | "active" | "frozen" | "reset";

export type Streak = {
  current: number;
  record: number;
  state: StreakState;
  days_without_study: number;
  days_left_to_lose: number | null;
  today_minutes: number;
  today_valid: boolean;
  last_valid_day: string | null;
};

export type StudySession = {
  id: number;
  started_at: string;
  ended_at: string | null;
  minutes: number | null;
  local_day: string;
  auto_closed: boolean;
  edited: boolean;
  topics: string[];
};

export type HistoryDay = { day: string; minutes: number; valid: boolean; topics: string[] };

export type History = {
  days: HistoryDay[];
  total_minutes: number;
  total_hours: number;
  topics: { topic: string; label: string; sessions: number }[];
};

export const VALID_MINUTES = 15;
export const MAX_SESSION_MINUTES = 240;

// The five topics of docs/negocio/negocio.md (codes stored by the API).
export const TOPICS: { code: string; label: string }[] = [
  { code: "ai_evolution", label: "Evolução da IA" },
  { code: "ai_agents", label: "Agentes de IA" },
  { code: "software_engineering", label: "Engenharia de software" },
  { code: "software_development", label: "Desenvolvimento de software" },
  { code: "emerging_methods", label: "Metodologias emergentes" },
];

export function topicLabel(code: string): string {
  return TOPICS.find((t) => t.code === code)?.label ?? code;
}

// Kept outside components: reading the clock is not allowed during render.
export function elapsedSeconds(startedAt: string, nowMs: number = Date.now()): number {
  return Math.max(0, Math.floor((nowMs - new Date(startedAt).getTime()) / 1000));
}

export function formatElapsed(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function streakHeadline(streak: Streak): string {
  if (streak.state === "none") return "Comece sua ofensiva hoje";
  const days = streak.current === 1 ? "1 dia" : `${streak.current} dias`;
  return streak.current > 0 ? `${days} de ofensiva` : "Ofensiva zerada";
}

export function streakWarning(streak: Streak): string | null {
  if (streak.state !== "frozen" || streak.today_valid) return null;
  if (streak.days_left_to_lose === 1) return "Último dia para salvar sua ofensiva!";
  return `Faltam ${streak.days_left_to_lose} dias para perder sua ofensiva.`;
}

// "9 de nov." from "2026-11-09" (a calendar date, formatted in UTC).
export function shortDay(isoDate: string): string {
  return new Intl.DateTimeFormat("pt-BR", { day: "numeric", month: "short", timeZone: "UTC" }).format(
    new Date(`${isoDate}T12:00:00Z`),
  );
}

export function formatTime(iso: string, timeZone = "America/Sao_Paulo"): string {
  return new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone }).format(
    new Date(iso),
  );
}
