// Shape of GET /digests/today (apps/api/services/digests.py: digest_view).

export type DigestItem = {
  position: number;
  title: string;
  url: string;
  source: string;
  format: "text" | "video" | "paper";
  format_label: string;
  minutes: number;
  topic: string;
  topic_label: string;
  level: string | null;
  level_label: string;
  language: string;
  summary: string;
  reason: string;
  consumed_at: string | null;
};

export type Digest = {
  date: string; // YYYY-MM-DD, the user's local day
  status: string;
  total_minutes: number;
  opening: string | null;
  generated_at: string;
  items: DigestItem[];
};

export type DigestResult =
  | { kind: "ready"; digest: Digest }
  | { kind: "missing" }
  | { kind: "error" };

// Server-only: the API is reachable inside the compose network, never from the browser.
export async function fetchTodayDigest(apiUrl: string): Promise<DigestResult> {
  try {
    const response = await fetch(`${apiUrl}/digests/today`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (response.status === 404) return { kind: "missing" };
    if (!response.ok) return { kind: "error" };
    return { kind: "ready", digest: (await response.json()) as Digest };
  } catch {
    return { kind: "error" };
  }
}

// "Sábado, 8 de novembro" from "2026-11-08" (a calendar date, so formatted in UTC).
export function formatDay(isoDate: string): string {
  const day = new Date(`${isoDate}T12:00:00Z`);
  const text = new Intl.DateTimeFormat("pt-BR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(day);
  return text.charAt(0).toUpperCase() + text.slice(1); // "Quarta-feira, 25 de novembro"
}

export function isSafeLink(url: string): boolean {
  return url.startsWith("https://");
}
