import type { ModuleOf } from "@/lib/types";
import { Calendar, NewsList, useView } from "./News";

const VIEWS = ["Headlines", "Policy impact", "Calendar"] as const;

export function M09Domestic({ module, query }: { module: ModuleOf<"domestic">; query: string }) {
  const d = module.data;
  const [view, tabs] = useView(VIEWS, "Domestic view");
  return (
    <>
      <div className="mb-2">{tabs}</div>
      {view === "Headlines" && <NewsList items={d.news} query={query} />}
      {view === "Calendar" && <Calendar events={d.calendar} query={query} />}
      {view === "Policy impact" && (d.impact_cards.length === 0 ? <p className="dim">No policy decisions in recent headlines.</p> : (
        <ul className="news">
          {d.impact_cards.map((c) => (
            <li key={c.event}>
              <strong>{c.event}</strong> <span className="small dim">takes effect: {c.lag}</span>
              <div>
                {c.positive.length > 0 && <span className="up">▲ {c.positive.join(", ")} </span>}
                {c.negative.length > 0 && <span className="down">▼ {c.negative.join(", ")}</span>}
              </div>
              <p className="small">{c.why}</p>
              <p className="small dim">{c.link ? <a href={c.link} target="_blank" rel="noopener noreferrer">{c.headline}</a> : c.headline}</p>
            </li>
          ))}
        </ul>
      ))}
    </>
  );
}
