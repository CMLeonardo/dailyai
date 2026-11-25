"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  TOPICS,
  VALID_MINUTES,
  elapsedSeconds,
  formatElapsed,
  streakHeadline,
  streakWarning,
  type Streak,
  type StudySession,
} from "@/lib/study";

type Phase = "idle" | "running" | "choosing" | "saving";

async function send(url: string, body: unknown): Promise<{ ok: boolean; data: Record<string, unknown> }> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    return { ok: response.ok, data: await response.json().catch(() => ({})) };
  } catch {
    return { ok: false, data: { detail: "Sem conexão. Tente de novo." } };
  }
}

export function StudyCard({
  initialStreak,
  initialSession,
}: {
  initialStreak: Streak;
  initialSession: StudySession | null;
}) {
  const router = useRouter();
  const [streak, setStreak] = useState(initialStreak);
  const [session, setSession] = useState(initialSession);
  const [phase, setPhase] = useState<Phase>(initialSession ? "running" : "idle");
  const [seconds, setSeconds] = useState(() =>
    initialSession ? elapsedSeconds(initialSession.started_at) : 0,
  );
  const [topics, setTopics] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (phase !== "running" || session === null) return;
    const timer = setInterval(() => setSeconds(elapsedSeconds(session.started_at)), 1000);
    return () => clearInterval(timer);
  }, [phase, session]);

  async function start() {
    setError(null);
    const result = await send("/api/study/start", {});
    if (!result.ok) {
      setError(String(result.data.detail ?? "Não foi possível iniciar."));
      return;
    }
    const opened = result.data.session as StudySession;
    setSession(opened);
    setSeconds(elapsedSeconds(opened.started_at));
    setPhase("running");
  }

  async function save() {
    if (session === null) return;
    setPhase("saving");
    setError(null);
    const result = await send(`/api/study/sessions/${session.id}/finish`, { topics });
    if (!result.ok) {
      setError(String(result.data.detail ?? "Não foi possível salvar."));
      setPhase("choosing");
      return;
    }
    setStreak(result.data.streak as Streak);
    setSession(null);
    setTopics([]);
    setPhase("idle");
    router.refresh();
  }

  function toggle(code: string) {
    setTopics((current) =>
      current.includes(code) ? current.filter((t) => t !== code) : [...current, code],
    );
  }

  const warning = streakWarning(streak);
  const missing = Math.max(0, VALID_MINUTES - streak.today_minutes);

  return (
    <section className="study" data-testid="study-card">
      <div className="streak-row">
        <p className="streak-headline" data-testid="streak-headline">
          <span aria-hidden="true">🔥</span> {streakHeadline(streak)}
        </p>
        <p className="streak-record">Recorde: {streak.record}</p>
      </div>
      {warning ? (
        <p className="streak-warning" role="status">
          <span aria-hidden="true">⚠️</span> {warning}
        </p>
      ) : null}
      <p className="streak-today" data-testid="streak-today">
        {streak.today_valid
          ? `Hoje: ${streak.today_minutes} min · dia garantido ✓`
          : `Hoje: ${streak.today_minutes} de ${VALID_MINUTES} min · faltam ${missing} min`}
      </p>

      {phase === "idle" ? (
        <button type="button" className="primary" onClick={start}>
          Iniciar estudo
        </button>
      ) : null}

      {phase === "running" ? (
        <div className="running">
          <p className="timer" data-testid="study-timer" aria-live="off">
            Estudando há <strong>{formatElapsed(seconds)}</strong>
          </p>
          <button type="button" className="primary" onClick={() => setPhase("choosing")}>
            Finalizar estudo
          </button>
        </div>
      ) : null}

      {phase === "choosing" || phase === "saving" ? (
        <div className="choose">
          <p className="choose-title">O que você estudou?</p>
          <div className="chips" role="group" aria-label="Temas estudados">
            {TOPICS.map((t) => (
              <button
                key={t.code}
                type="button"
                className={topics.includes(t.code) ? "chip selected" : "chip"}
                aria-pressed={topics.includes(t.code)}
                onClick={() => toggle(t.code)}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div className="choose-actions">
            <button type="button" className="secondary" onClick={() => setPhase("running")}>
              Continuar estudando
            </button>
            <button type="button" className="primary" onClick={save} disabled={phase === "saving"}>
              {phase === "saving" ? "Salvando…" : "Salvar"}
            </button>
          </div>
        </div>
      ) : null}

      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
