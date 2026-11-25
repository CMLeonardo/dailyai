import type { DigestItem } from "@/lib/digest";
import { isSafeLink } from "@/lib/digest";

const FORMAT_ICON: Record<DigestItem["format"], string> = {
  text: "📄",
  video: "🎬",
  paper: "📑",
};

export function PillItem({ item }: { item: DigestItem }) {
  return (
    <article className="item" data-testid="pill-item">
      <div className="item-meta">
        <span className="badge">
          <span aria-hidden="true">{FORMAT_ICON[item.format] ?? "📄"}</span> {item.format_label}
        </span>
        <span className="badge">{item.minutes} min</span>
        <span className="badge topic">{item.topic_label}</span>
        {item.level_label ? <span className="badge">{item.level_label}</span> : null}
      </div>
      <h2 className="item-title">
        {item.position}. {item.title}
      </h2>
      <p className="item-source">{item.source}</p>
      <p className="item-summary">{item.summary}</p>
      <p className="item-reason">
        <strong>Por que está aqui:</strong> {item.reason}
      </p>
      {isSafeLink(item.url) ? (
        <a className="open" href={item.url} target="_blank" rel="noopener noreferrer">
          Abrir
        </a>
      ) : null}
    </article>
  );
}
