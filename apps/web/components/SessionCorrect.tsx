"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { MAX_SESSION_MINUTES } from "@/lib/study";

export function SessionCorrect({ sessionId, minutes }: { sessionId: number; minutes: number }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState(String(minutes));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    const parsed = Number(value);
    if (!Number.isInteger(parsed) || parsed < 0 || parsed > MAX_SESSION_MINUTES) {
      setError(`Informe um número de 0 a ${MAX_SESSION_MINUTES}.`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const response = await fetch(`/api/study/sessions/${sessionId}`, {
        method: "PATCH",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ minutes: parsed }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        setError(String(data.detail ?? "Não foi possível corrigir."));
        return;
      }
      setOpen(false);
      router.refresh();
    } catch {
      setError("Sem conexão. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  if (!open) {
    return (
      <button type="button" className="link-button" onClick={() => setOpen(true)}>
        Corrigir duração
      </button>
    );
  }
  return (
    <div className="correct">
      <label>
        Minutos estudados
        <input
          type="number"
          inputMode="numeric"
          min={0}
          max={MAX_SESSION_MINUTES}
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
      </label>
      <button type="button" className="primary small" onClick={save} disabled={saving}>
        {saving ? "Salvando…" : "Salvar"}
      </button>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
