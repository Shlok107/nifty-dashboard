import { useMemo, useState } from "react";
import { day, newsTime } from "@/lib/format";
import type { CalendarEvent, NewsItem } from "@/lib/types";
import { TabRow } from "../shell/bits";

const ALL = "All";
const PAGE = 12;
const DAYS: Record<string, number> = { "1 day": 1, "3 days": 3, "10 days": 10 };

export function matches(item: { title: string; region: string; type: string; source: string }, query: string): boolean {
  const q = query.trim().toLowerCase();
  return !q || `${item.title} ${item.region} ${item.type} ${item.source}`.toLowerCase().includes(q);
}

function Pick({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return (
    <select className="field" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value={ALL}>{label}: all</option>
      {options.map((o) => <option key={o}>{o}</option>)}
    </select>
  );
}

export function NewsList({ items, query, regions = false }: { items: NewsItem[]; query: string; regions?: boolean }) {
  const [region, setRegion] = useState(ALL);
  const [type, setType] = useState(ALL);
  const [impact, setImpact] = useState(ALL);
  const [age, setAge] = useState(ALL);
  const [shown, setShown] = useState(PAGE);
  // ages count from the newest item, so saved and simulated news can be filtered too
  const newest = items.length ? Math.max(...items.map((i) => Date.parse(i.time_ist))) : 0;
  const list = useMemo(() => items.filter((i) =>
    matches(i, query) && (region === ALL || i.region === region) && (type === ALL || i.type === type) &&
    (impact === ALL || i.impact === impact) && (age === ALL || newest - Date.parse(i.time_ist) <= DAYS[age] * 86_400_000)),
  [items, query, region, type, impact, age, newest]);
  const values = (k: "region" | "type") => [...new Set(items.map((i) => i[k]))].sort();
  return (
    <>
      <div className="row mb-1">
        {regions && <Pick label="Region" value={region} options={values("region")} onChange={setRegion} />}
        <Pick label="Type" value={type} options={values("type")} onChange={setType} />
        <Pick label="Impact" value={impact} options={["High", "Med", "Low"]} onChange={setImpact} />
        <Pick label="Period" value={age} options={Object.keys(DAYS)} onChange={setAge} />
      </div>
      {list.length === 0 && <p className="dim">No headlines match. Clear the search or the filters.</p>}
      <ul className="news">
        {list.slice(0, shown).map((i) => (
          <li key={i.title + i.time_ist}>
            {i.link ? <a href={i.link} target="_blank" rel="noopener noreferrer">{i.title}</a> : i.title}
            <div className="small dim">
              <span className={`impact-${i.impact}`}>{i.impact} impact</span>, {i.type}, {regions ? `${i.region}, ` : ""}{i.source},{" "}
              <span className="n">{newsTime(i.time_ist, i.date_only)}</span>{i.session_overlap ? ` (${i.session_overlap})` : ""}
            </div>
          </li>
        ))}
      </ul>
      {list.length > shown && <button type="button" className="btn tiny mt-2" onClick={() => setShown(shown + PAGE)}>Show more ({list.length - shown})</button>}
    </>
  );
}

export function Calendar({ events, query }: { events: CalendarEvent[]; query: string }) {
  const list = events.filter((e) => matches(e, query));
  if (!list.length) return <p className="dim">Nothing scheduled in the next 14 days.</p>;
  return (
    <div className="scroll" tabIndex={0}>
      <table>
        <thead><tr><th>When (IST)</th><th style={{ textAlign: "left" }}>Event</th><th>Impact</th><th>Previous</th><th>Consensus</th><th>Actual</th></tr></thead>
        <tbody>
          {list.map((e) => (
            <tr key={e.date + e.title}>
              <td className="whitespace-nowrap">{day(e.date)} <span className="n">{e.time_ist ?? "time n/a"}</span></td>
              <td style={{ textAlign: "left" }} title={e.source}>{e.title}{!e.confirmed && <span className="flag"> (unconfirmed)</span>}</td>
              <td className={`impact-${e.impact}`}>{e.impact}</td>
              <td className="n">{e.previous ?? "–"}</td><td className="n">{e.consensus ?? "–"}</td><td className="n">{e.actual ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function useView<T extends string>(views: readonly T[], label: string) {
  const [view, setView] = useState<T>(views[0]);
  return [view, <TabRow key="tabs" label={label} tabs={views} value={view} onChange={setView} />] as const;
}
