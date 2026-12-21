import { day, num } from "@/lib/format";
import type { ModuleOf } from "@/lib/types";

const TITLE = { bull: "▲ Bull case", base: "Base case", bear: "▼ Bear case" };
const COLOR = { bull: "var(--up)", base: "var(--ink-3)", bear: "var(--down)" };

export function M06Projections({ module }: { module: ModuleOf<"projections"> }) {
  const d = module.data;
  const range = (a: number, b: number) => `${num(a, 0)}–${num(b, 0)}`;
  return (
    <>
      <div className="flex gap-0.5" style={{ height: 12 }} role="img" aria-label={d.scenarios.map((s) => `${s.name} ${s.probability}%`).join(", ")}>
        {d.scenarios.map((s) => <div key={s.name} style={{ width: `${s.probability}%`, background: COLOR[s.name], borderRadius: 2 }} />)}
      </div>
      {d.scenarios.map((s) => (
        <article key={s.name}>
          <h3>
            {TITLE[s.name]} <span className="n">{s.probability}%</span>{" "}
            <span className="n dim">{s.name === "base" ? `range ${range(s.target_low, s.target_high)}` : `target ${num(s.target_low, 0)}`}</span>
          </h3>
          <ul className="small dim list-disc pl-5">{s.triggers.map((t) => <li key={t}>{t}</li>)}</ul>
          <p className="small">Wrong if: {s.invalidation}</p>
        </article>
      ))}
      <h3>Probability cone <span className="small dim">(one day is about ±{num(d.sigma_daily_pct)}%)</span></h3>
      <table>
        <thead><tr><th>By</th><th>About 68% of the time</th><th>About 95% of the time</th></tr></thead>
        <tbody>
          {d.cone.filter((c) => [1, 5, 10, 20].includes(c.n)).map((c) => (
            <tr key={c.n}><td>{day(c.date)}</td><td className="n">{range(c.low1, c.high1)}</td><td className="n">{range(c.low2, c.high2)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="small faint mt-2">{d.disclaimer}</p>
    </>
  );
}
