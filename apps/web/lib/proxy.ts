// Write proxy from the browser to the internal API.
//
// No login yet (personal phase, Tailscale-only). To stop another website opened on the same
// phone from triggering actions here (CSRF), writes are accepted only when the browser marks
// them as same-origin and the body is JSON (a cross-site JSON POST needs a CORS preflight,
// which this app never grants). The login phase adds real authentication on top.

import { apiUrl } from "@/lib/api";

const FORBIDDEN = { detail: "Requisição não permitida." };

export function isSameOrigin(request: Request): boolean {
  const site = request.headers.get("sec-fetch-site");
  if (site !== null) return site === "same-origin";
  const origin = request.headers.get("origin");
  if (origin === null) return false;
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

function isJson(request: Request): boolean {
  return (request.headers.get("content-type") ?? "").startsWith("application/json");
}

export async function forwardWrite(
  request: Request,
  method: "POST" | "PATCH",
  path: string,
): Promise<Response> {
  if (!isSameOrigin(request) || !isJson(request)) {
    return Response.json(FORBIDDEN, { status: 403 });
  }
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json({ detail: "Dados inválidos." }, { status: 400 });
  }
  try {
    const response = await fetch(`${apiUrl()}${path}`, {
      method,
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body ?? {}),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data = await response.json().catch(() => ({}));
    return Response.json(data, { status: response.status });
  } catch {
    return Response.json({ detail: "Não foi possível falar com o servidor." }, { status: 502 });
  }
}

export async function forwardRead(request: Request, path: string): Promise<Response> {
  if (!isSameOrigin(request)) return Response.json(FORBIDDEN, { status: 403 });
  try {
    const response = await fetch(`${apiUrl()}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    return Response.json(await response.json().catch(() => ({})), { status: response.status });
  } catch {
    return Response.json({ detail: "Não foi possível falar com o servidor." }, { status: 502 });
  }
}
