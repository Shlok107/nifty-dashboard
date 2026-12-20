import { useState } from "react";
import { num } from "@/lib/format";
import type { Alert, Quote } from "@/lib/watch";
import { Delta } from "./bits";

export function Watchlist({ list, watched, toggle, alerts, setAlerts, query }: {
  list: Quote[]; watched: string[]; toggle: (key: string) => void; alerts: Alert[];
  setAlerts: (next: (prev: Alert[]) => Alert[]) => void; query: string;
}) {
  const [draft, setDraft] = useState({ key: "nifty", op: "above" as Alert["op"], value: "" });
  const match = (q: Quote) => `${q.key} ${q.name}`.toLowerCase().includes(query.trim().toLowerCase());
  const name = (key: string) => list.find((q) => q.key === key)?.name ?? key;
  const value = Number(draft.value);
  const valid = draft.value.trim() !== "" && Number.isFinite(value);

  function add(e: React.FormEvent) {
    e.preventDefault();
    if (!valid) return;
    if (alerts.length === 0 && "Notification" in window && Notification.permission === "default") {
      void Notification.requestPermission();
    }
    setAlerts((prev) => [...prev, { id: `${Date.now()}`, key: draft.key, op: draft.op, value, armed: true }]);
    setDraft({ ...draft, value: "" });
  }

  return (
    <>
      <h3>Alerts</h3>
      <form className="row" onSubmit={add}>
        <select className="field" aria-label="What to watch" value={draft.key} onChange={(e) => setDraft({ ...draft, key: e.target.value })}>
          {list.map((q) => <option key={q.key} value={q.key}>{q.name}</option>)}
        </select>
        <select className="field" aria-label="Condition" value={draft.op} onChange={(e) => setDraft({ ...draft, op: e.target.value as Alert["op"] })}>
          <option value="above">above</option>
          <option value="below">below</option>
        </select>
        <input className="field" inputMode="decimal" aria-label="Level" placeholder="Level" size={9} value={draft.value}
          onChange={(e) => setDraft({ ...draft, value: e.target.value })} />
        <button className="btn main" disabled={!valid}>Add alert</button>
      </form>
      {alerts.length === 0 && <p className="small dim">No alerts yet. They are checked on every update while this page is open.</p>}
      <ul className="news">
        {alerts.map((a) => (
          <li key={a.id} className="row">
            <span>{name(a.key)} {a.op} <span className="n">{num(a.value)}</span></span>
            <span className="small dim">{a.armed ? "armed" : "fired"}</span>
            {!a.armed && (
              <button type="button" className="btn tiny"
                onClick={() => setAlerts((p) => p.map((x) => (x.id === a.id ? { ...x, armed: true } : x)))}>Re-arm</button>
            )}
            <button type="button" className="btn tiny" onClick={() => setAlerts((p) => p.filter((x) => x.id !== a.id))}>Delete</button>
          </li>
        ))}
      </ul>
      <h3>Watchlist</h3>
      <table>
        <thead><tr><th>Name</th><th>Last</th><th>Today</th><th>Watching</th></tr></thead>
        <tbody>
          {[...list].filter(match).sort((a, b) => Number(watched.includes(b.key)) - Number(watched.includes(a.key))).map((q) => (
            <tr key={q.key}>
              <td>{q.name}</td>
              <td className="n">{num(q.value)}</td>
              <td><Delta v={q.change} /></td>
              <td>
                <button type="button" className="btn tiny" aria-pressed={watched.includes(q.key)} aria-label={`Watch ${q.name}`}
                  onClick={() => toggle(q.key)}>{watched.includes(q.key) ? "Yes" : "Add"}</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
