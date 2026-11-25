import type { Metadata } from "next";
import { connection } from "next/server";

import { SessionCorrect } from "@/components/SessionCorrect";
import { apiGet } from "@/lib/api";
import {
  VALID_MINUTES,
  formatTime,
  shortDay,
  streakHeadline,
  streakWarning,
  topicLabel,
  type History,
  type Streak,
  type StudySession,
} from "@/lib/study";

export const metadata: Metadata = { title: "Painel · DailyAI" };

const WEEKS = 12;

function level(minutes: number): number {
  if (minutes <= 0) return 0;
  if (minutes < VALID_MINUTES) return 1;
  if (minutes < 30) return 2;
  if (minutes < 60) return 3;
  return 4;
}

const STATE_LABEL: Record<Streak["state"], string> = {
  none: "Ainda sem estudos",
  active: "Ativa",
  frozen: "Congelada",
  reset: "Zerada",
};

export default async function PanelPage() {
  await connection();
  const [streak, history, sessions] = await Promise.all([
    apiGet<Streak>("/study/streak"),
    apiGet<History>(`/study/history?days=${WEEKS * 7}`),
    apiGet<{ sessions: StudySession[] }>("/study/sessions?days=14"),
  ]);

  if (!streak.ok || !history.ok || !sessions.ok) {
    return (
      <main className="page">
        <p className="brand">DailyAI</p>
        <section className="empty">
          <h1>Não foi possível carregar o painel agora.</h1>
          <p>Confira se o computador está ligado e tente de novo.</p>
        </section>
      </main>
    );
  }

  const s = streak.data;
  const days = history.data.days;
  const lastTwoWeeks = days.slice(-14);
  const maxMinutes = Math.max(VALID_MINUTES, ...lastTwoWeeks.map((d) => d.minutes));
  const warning = streakWarning(s);

  return (
    <main className="page">
      <header className="header">
        <p className="brand">DailyAI</p>
        <h1 className="day">Painel</h1>
      </header>

      <section className="stats" data-testid="panel-stats">
        <div className="stat">
          <p className="stat-value">🔥 {s.current}</p>
          <p className="stat-label">{streakHeadline(s)}</p>
        </div>
        <div className="stat">
          <p className="stat-value">🏆 {s.record}</p>
          <p className="stat-label">Recorde</p>
        </div>
        <div className="stat">
          <p className="stat-value">{history.data.total_hours.toLocaleString("pt-BR")} h</p>
          <p className="stat-label">Total estudado</p>
        </div>
      </section>
      <p className="panel-state" data-testid="panel-state">
        Ofensiva: <strong>{STATE_LABEL[s.state]}</strong>
        {warning ? ` · ${warning}` : ""}
      </p>

      <section className="card">
        <h2 className="section-title">Últimas {WEEKS} semanas</h2>
        <div className="calendar" data-testid="calendar" role="img" aria-label="Calendário de estudo">
          {days.map((d) => (
            <span
              key={d.day}
              className={`cell l${level(d.minutes)}`}
              title={`${shortDay(d.day)}: ${d.minutes} min`}
            />
          ))}
        </div>
        <p className="legend">
          Menos <span className="cell l0" /> <span className="cell l1" /> <span className="cell l2" />{" "}
          <span className="cell l3" /> <span className="cell l4" /> Mais
        </p>
      </section>

      <section className="card">
        <h2 className="section-title">Minutos por dia (14 dias)</h2>
        <div className="bars" data-testid="bars">
          {lastTwoWeeks.map((d) => (
            <div key={d.day} className="bar-col" title={`${shortDay(d.day)}: ${d.minutes} min`}>
              <div
                className={d.valid ? "bar valid" : "bar"}
                style={{ height: `${Math.round((d.minutes / maxMinutes) * 100)}%` }}
              />
              <span className="bar-label">{shortDay(d.day).split(" ")[0]}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <h2 className="section-title">Temas estudados</h2>
        {history.data.topics.length === 0 ? (
          <p className="muted">Nenhum tema registrado ainda.</p>
        ) : (
          <ul className="topic-list">
            {history.data.topics.map((t) => (
              <li key={t.topic}>
                <span>{t.label}</span>
                <span className="muted">{t.sessions} sessões</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <h2 className="section-title">Sessões recentes</h2>
        {sessions.data.sessions.length === 0 ? (
          <p className="muted">Nenhuma sessão nos últimos 14 dias.</p>
        ) : (
          <ul className="session-list" data-testid="session-list">
            {sessions.data.sessions.map((session) => (
              <li key={session.id} data-testid="session-item">
                <div>
                  <strong>{shortDay(session.local_day)}</strong> · {formatTime(session.started_at)}
                  {session.ended_at === null ? " · em andamento" : ` · ${session.minutes} min`}
                  {session.auto_closed ? <span className="tag">fechada automaticamente</span> : null}
                  {session.edited ? <span className="tag">corrigida</span> : null}
                </div>
                {session.topics.length > 0 ? (
                  <p className="muted">{session.topics.map(topicLabel).join(", ")}</p>
                ) : null}
                {session.ended_at !== null && session.auto_closed ? (
                  <SessionCorrect sessionId={session.id} minutes={session.minutes ?? 0} />
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
