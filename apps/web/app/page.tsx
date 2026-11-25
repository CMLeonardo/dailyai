import { connection } from "next/server";

import { PillItem } from "@/components/PillItem";
import { fetchTodayDigest, formatDay } from "@/lib/digest";

export default async function TodayPage() {
  await connection(); // render per request and read API_URL at runtime
  const result = await fetchTodayDigest(process.env.API_URL ?? "http://api:8000");

  if (result.kind !== "ready") {
    return (
      <main className="page">
        <header className="header">
          <p className="brand">DailyAI</p>
        </header>
        <section className="empty" data-testid="pill-empty">
          {result.kind === "missing" ? (
            <>
              <h1>A pílula de hoje ainda não está pronta.</h1>
              <p>Ela é gerada todo dia às 5h. Volte daqui a pouco.</p>
            </>
          ) : (
            <>
              <h1>Não foi possível carregar a pílula agora.</h1>
              <p>Confira se o computador está ligado e tente de novo.</p>
            </>
          )}
        </section>
      </main>
    );
  }

  const { digest } = result;
  return (
    <main className="page">
      <header className="header">
        <p className="brand">DailyAI</p>
        <h1 className="day">{formatDay(digest.date)}</h1>
        <p className="total" data-testid="pill-total">
          {digest.items.length} itens · {digest.total_minutes} min
        </p>
      </header>
      {digest.opening ? <p className="opening">{digest.opening}</p> : null}
      <section className="items">
        {digest.items.map((item) => (
          <PillItem key={item.position} item={item} />
        ))}
      </section>
    </main>
  );
}
